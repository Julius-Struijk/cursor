"""
Review Response AI Agent for Veterinary Clinics
A lightweight Python-based AI agent that monitors Google Business Profile reviews,
analyzes sentiment using OpenAI, and generates personalized responses.
"""

import json
import hashlib
import smtplib
import os
import time
from datetime import datetime
from email.mime.text import MIMEText
from typing import Dict, List, Optional, Any
from collections import defaultdict

from fastapi import FastAPI, HTTPException, Depends, Header, UploadFile, File, Query
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field
import openai
from googleapiclient.discovery import build
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
import uvicorn

# Initialize FastAPI app
app = FastAPI(
    title="Review Response AI Agent",
    description="AI-powered review monitoring and response system for veterinary clinics",
    version="1.0.0",
    docs_url="/v1/docs"
)

# Initialize OpenAI client
openai.api_key = os.getenv("OPENAI_API_KEY")

# In-memory storage for policies, logs, and rate limiting
policies_store = {}
review_logs = []
rate_limit_store = defaultdict(list)

# Default policies
DEFAULT_POLICIES = {
    "positive": {
        "template": "Thank you so much for your wonderful review! We're thrilled to hear about your positive experience with our veterinary team.",
        "escalate": False
    },
    "cost_complaint": {
        "template": "We understand your concern about pricing. We strive to provide transparent, fair pricing for quality veterinary care. Please contact us to discuss your concerns.",
        "escalate": False
    },
    "wait_time": {
        "template": "We apologize for the wait time. We're working to improve our scheduling system to better serve you and your pet.",
        "escalate": False
    },
    "service_quality": {
        "template": "We take all feedback seriously and are committed to providing the best care for your pet. Please contact us so we can address your concerns directly.",
        "escalate": True
    },
    "severe_incident": {
        "template": "",
        "escalate": True
    }
}

# Escalation keywords
ESCALATION_KEYWORDS = [
    "pet died", "death", "died", "killed", "injury", "injured", "hurt", "harm",
    "negligence", "malpractice", "lawsuit", "sue", "attorney", "lawyer"
]

# Pydantic Models
class ReviewerInfo(BaseModel):
    name: str
    profile_url: Optional[str] = None

class ReviewData(BaseModel):
    review_id: str
    text: str
    rating: int = Field(ge=1, le=5)
    reviewer: ReviewerInfo
    location_id: str

class SentimentAnalysis(BaseModel):
    category: str  # positive, negative, neutral
    sub_issues: List[str] = []
    confidence: float = Field(ge=0.0, le=1.0)

class EscalationDetails(BaseModel):
    reason: str
    keywords_found: List[str]
    email_sent: bool
    timestamp: datetime

class ProcessReviewRequest(BaseModel):
    review_data: ReviewData
    policies: Optional[Dict[str, Any]] = None
    escalation_email: Optional[str] = None
    auto_reply: bool = True

class ProcessReviewResponse(BaseModel):
    sentiment: SentimentAnalysis
    generated_response: Optional[str] = None
    escalated: bool
    escalation_details: Optional[EscalationDetails] = None
    status: str

class BatchProcessRequest(BaseModel):
    reviews: List[ProcessReviewRequest]

class HealthResponse(BaseModel):
    status: str
    timestamp: datetime
    version: str

# Authentication and Rate Limiting
security = HTTPBearer()

def verify_api_key(x_api_key: str = Header(...)):
    """Verify API key from header"""
    expected_key = os.getenv("API_KEY", "default-api-key-change-me")
    if x_api_key != expected_key:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return x_api_key

def rate_limit_check(client_ip: str = "default"):
    """Simple in-memory rate limiting: 50 calls per minute"""
    current_time = time.time()
    minute_ago = current_time - 60
    
    # Clean old entries
    rate_limit_store[client_ip] = [
        timestamp for timestamp in rate_limit_store[client_ip] 
        if timestamp > minute_ago
    ]
    
    # Check rate limit
    if len(rate_limit_store[client_ip]) >= 50:
        raise HTTPException(status_code=429, detail="Rate limit exceeded: 50 calls per minute")
    
    # Add current request
    rate_limit_store[client_ip].append(current_time)

# Helper Functions
def anonymize_text(text: str, reviewer_name: str) -> str:
    """Anonymize PII by hashing names"""
    name_hash = hashlib.md5(reviewer_name.encode()).hexdigest()[:8]
    return text.replace(reviewer_name, f"Customer_{name_hash}")

def detect_escalation_keywords(text: str) -> List[str]:
    """Detect escalation keywords in review text"""
    text_lower = text.lower()
    found_keywords = []
    for keyword in ESCALATION_KEYWORDS:
        if keyword in text_lower:
            found_keywords.append(keyword)
    return found_keywords

def send_escalation_email(review_data: ReviewData, escalation_email: str, reason: str, keywords: List[str]) -> bool:
    """Send escalation email using SMTP"""
    try:
        smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = os.getenv("SMTP_USER")
        smtp_password = os.getenv("SMTP_PASSWORD")
        
        if not all([smtp_user, smtp_password]):
            print("SMTP credentials not configured")
            return False
        
        subject = f"URGENT: Review Escalation Required - {review_data.location_id}"
        body = f"""
URGENT REVIEW ESCALATION

Review ID: {review_data.review_id}
Rating: {review_data.rating}/5
Reviewer: {review_data.reviewer.name}
Location: {review_data.location_id}

Escalation Reason: {reason}
Keywords Found: {', '.join(keywords)}

Review Text:
{review_data.text}

Please handle this review immediately and respond appropriately.

Time: {datetime.now().isoformat()}
        """
        
        msg = MIMEText(body)
        msg['Subject'] = subject
        msg['From'] = smtp_user
        msg['To'] = escalation_email
        
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        
        return True
    except Exception as e:
        print(f"Failed to send escalation email: {e}")
        return False

def analyze_sentiment_with_openai(review_text: str, reviewer_name: str) -> SentimentAnalysis:
    """Analyze review sentiment using OpenAI GPT-4o-mini"""
    try:
        # Anonymize text before sending to OpenAI
        anonymized_text = anonymize_text(review_text, reviewer_name)
        
        prompt = f"""
        Analyze this veterinary clinic review for sentiment and issues:
        
        Review: "{anonymized_text}"
        
        Classify the sentiment as: positive, negative, or neutral
        Identify sub-issues from: cost_complaint, wait_time, service_quality, staff_behavior, cleanliness, communication
        Provide confidence score (0.0-1.0)
        
        Respond in JSON format:
        {{
            "category": "positive|negative|neutral",
            "sub_issues": ["issue1", "issue2"],
            "confidence": 0.95
        }}
        """
        
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=200
        )
        
        result = json.loads(response.choices[0].message.content)
        return SentimentAnalysis(**result)
        
    except Exception as e:
        print(f"OpenAI sentiment analysis failed: {e}")
        # Fallback sentiment analysis
        if any(word in review_text.lower() for word in ["great", "excellent", "amazing", "love"]):
            category = "positive"
        elif any(word in review_text.lower() for word in ["bad", "terrible", "awful", "hate"]):
            category = "negative"
        else:
            category = "neutral"
            
        return SentimentAnalysis(category=category, sub_issues=[], confidence=0.5)

def generate_response_with_openai(review_data: ReviewData, sentiment: SentimentAnalysis, policies: Dict) -> str:
    """Generate personalized response using OpenAI"""
    try:
        # Get relevant policy
        policy_key = sentiment.category
        if sentiment.sub_issues:
            policy_key = sentiment.sub_issues[0]  # Use first sub-issue
        
        policy = policies.get(policy_key, policies.get("positive", DEFAULT_POLICIES["positive"]))
        
        prompt = f"""
        Generate a professional, empathetic response to this veterinary clinic review:
        
        Review Rating: {review_data.rating}/5
        Review Text: "{review_data.text}"
        Sentiment: {sentiment.category}
        Issues: {', '.join(sentiment.sub_issues)}
        
        Policy Template: "{policy.get('template', '')}"
        
        Requirements:
        - Professional and empathetic tone
        - Acknowledge specific concerns mentioned
        - Keep response under 150 words
        - Include business name as "our veterinary clinic"
        - Personalize based on the review content
        
        Generate only the response text, no additional formatting.
        """
        
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=200
        )
        
        return response.choices[0].message.content.strip()
        
    except Exception as e:
        print(f"OpenAI response generation failed: {e}")
        # Fallback response
        if sentiment.category == "positive":
            return "Thank you for your wonderful review! We're delighted to hear about your positive experience with our veterinary team."
        else:
            return "Thank you for your feedback. We take all comments seriously and will use this to improve our services."

def post_reply_to_google(review_id: str, location_id: str, response_text: str, oauth_token: str) -> bool:
    """Post reply to Google Business Profile review"""
    try:
        credentials = Credentials(token=oauth_token)
        service = build('mybusiness', 'v4', credentials=credentials)
        
        reply_body = {
            'comment': response_text
        }
        
        service.accounts().locations().reviews().updateReply(
            name=f"accounts/*/locations/{location_id}/reviews/{review_id}",
            body=reply_body
        ).execute()
        
        return True
    except Exception as e:
        print(f"Failed to post reply to Google: {e}")
        return False

# API Endpoints
@app.get("/v1/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(),
        version="1.0.0"
    )

@app.get("/v1/fetch_reviews")
async def fetch_reviews(
    location_id: str = Query(...),
    oauth_token: str = Query(...),
    api_key: str = Depends(verify_api_key)
):
    """Fetch reviews from Google Business Profile"""
    rate_limit_check()
    
    try:
        credentials = Credentials(token=oauth_token)
        service = build('mybusiness', 'v4', credentials=credentials)
        
        reviews = service.accounts().locations().reviews().list(
            parent=f"accounts/*/locations/{location_id}"
        ).execute()
        
        return {"reviews": reviews.get('reviews', [])}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch reviews: {str(e)}")

@app.post("/v1/process_review", response_model=ProcessReviewResponse)
async def process_review(
    request: ProcessReviewRequest,
    api_key: str = Depends(verify_api_key)
):
    """Process a single review"""
    rate_limit_check()
    
    try:
        # Use provided policies or defaults
        active_policies = request.policies or DEFAULT_POLICIES
        
        # Analyze sentiment
        sentiment = analyze_sentiment_with_openai(
            request.review_data.text,
            request.review_data.reviewer.name
        )
        
        # Check for escalation keywords
        escalation_keywords = detect_escalation_keywords(request.review_data.text)
        should_escalate = bool(escalation_keywords) or sentiment.category == "negative" and any(
            issue in ["service_quality"] for issue in sentiment.sub_issues
        )
        
        escalation_details = None
        generated_response = None
        status = "analyzed"
        
        if should_escalate:
            # Handle escalation
            escalation_details = EscalationDetails(
                reason="Severe keywords detected" if escalation_keywords else "Service quality issues",
                keywords_found=escalation_keywords,
                email_sent=False,
                timestamp=datetime.now()
            )
            
            if request.escalation_email:
                email_sent = send_escalation_email(
                    request.review_data,
                    request.escalation_email,
                    escalation_details.reason,
                    escalation_keywords
                )
                escalation_details.email_sent = email_sent
            
            status = "escalated"
        else:
            # Generate response
            generated_response = generate_response_with_openai(
                request.review_data,
                sentiment,
                active_policies
            )
            status = "response_generated"
        
        # Log the processed review
        review_logs.append({
            "review_id": request.review_data.review_id,
            "timestamp": datetime.now().isoformat(),
            "sentiment": sentiment.dict(),
            "escalated": should_escalate,
            "status": status
        })
        
        return ProcessReviewResponse(
            sentiment=sentiment,
            generated_response=generated_response,
            escalated=should_escalate,
            escalation_details=escalation_details,
            status=status
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process review: {str(e)}")

@app.post("/v1/batch_process")
async def batch_process_reviews(
    request: BatchProcessRequest,
    api_key: str = Depends(verify_api_key)
):
    """Process multiple reviews in batch (max 20)"""
    rate_limit_check()
    
    if len(request.reviews) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 reviews per batch")
    
    results = []
    for review_request in request.reviews:
        try:
            result = await process_review(review_request, api_key)
            results.append(result)
        except Exception as e:
            results.append({
                "error": str(e),
                "review_id": review_request.review_data.review_id
            })
    
    return {"results": results, "processed_count": len(results)}

@app.post("/v1/upload_policies")
async def upload_policies(
    file: UploadFile = File(...),
    api_key: str = Depends(verify_api_key)
):
    """Upload JSON policies file"""
    rate_limit_check()
    
    try:
        content = await file.read()
        policies = json.loads(content.decode('utf-8'))
        
        # Validate policies structure
        for key, policy in policies.items():
            if not isinstance(policy, dict) or 'template' not in policy:
                raise ValueError(f"Invalid policy format for key: {key}")
        
        # Generate policy ID and store
        policy_id = hashlib.md5(content).hexdigest()[:16]
        policies_store[policy_id] = policies
        
        return {
            "policy_id": policy_id,
            "policies_count": len(policies),
            "status": "uploaded"
        }
        
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON format")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to upload policies: {str(e)}")

@app.get("/v1/logs")
async def get_logs(
    limit: int = Query(50, le=100),
    api_key: str = Depends(verify_api_key)
):
    """Get processing logs"""
    return {"logs": review_logs[-limit:], "total_count": len(review_logs)}

if __name__ == "__main__":
    # For local development
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )

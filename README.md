<<<<<<< Current (Your changes)
# cursor
=======
# Review Response AI Agent

A lightweight Python-based AI agent for veterinary clinics and pet boarding facilities that automates Google Business Profile review monitoring, sentiment analysis, and response generation.

## Features

- **Review Monitoring**: Fetch reviews from Google Business Profile API
- **AI Sentiment Analysis**: OpenAI-powered sentiment classification and issue detection
- **Automated Responses**: Generate personalized responses based on configurable policies
- **Smart Escalation**: Automatically escalate severe cases (pet death, injury, negligence) via email
- **Batch Processing**: Handle up to 20 reviews in a single API call
- **Rate Limiting**: 50 calls per minute protection
- **Privacy**: Anonymizes PII before OpenAI processing

## Quick Start Guide

### 1. Installation

```bash
# Clone or download the files
pip install -r requirements.txt
```

### 2. Environment Setup

Create a `.env` file or set environment variables:

```bash
# Required
export OPENAI_API_KEY="your-openai-api-key"
export API_KEY="your-custom-api-key-for-authentication"

# Optional (for email escalations)
export SMTP_HOST="smtp.gmail.com"
export SMTP_PORT="587"
export SMTP_USER="your-email@gmail.com"
export SMTP_PASSWORD="your-app-password"
```

### 3. Run the Server

```bash
# Development mode
python main.py

# Or with uvicorn directly
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at:
- **API Base**: `http://localhost:8000/v1/`
- **Swagger Docs**: `http://localhost:8000/v1/docs`

### 4. Google Business Profile Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project and enable the "My Business API"
3. Create OAuth 2.0 credentials
4. Get your location ID from Google My Business
5. Generate an OAuth token for API access

## API Endpoints

### Health Check
```bash
curl -X GET "http://localhost:8000/v1/health"
```

### Fetch Reviews
```bash
curl -X GET "http://localhost:8000/v1/fetch_reviews?location_id=YOUR_LOCATION_ID&oauth_token=YOUR_TOKEN" \
  -H "X-API-Key: your-custom-api-key"
```

### Process Single Review
```bash
curl -X POST "http://localhost:8000/v1/process_review" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-custom-api-key" \
  -d '{
    "review_data": {
      "review_id": "review123",
      "text": "Great service! My dog loved the vet.",
      "rating": 5,
      "reviewer": {
        "name": "John Doe",
        "profile_url": "https://maps.google.com/user123"
      },
      "location_id": "your-location-id"
    },
    "escalation_email": "manager@vetclinic.com",
    "auto_reply": true
  }'
```

### Batch Process Reviews
```bash
curl -X POST "http://localhost:8000/v1/batch_process" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-custom-api-key" \
  -d '{
    "reviews": [
      {
        "review_data": {
          "review_id": "review123",
          "text": "Great service!",
          "rating": 5,
          "reviewer": {"name": "John Doe"},
          "location_id": "your-location-id"
        },
        "auto_reply": true
      }
    ]
  }'
```

### Upload Custom Policies
```bash
curl -X POST "http://localhost:8000/v1/upload_policies" \
  -H "X-API-Key: your-custom-api-key" \
  -F "file=@policies.json"
```

Example `policies.json`:
```json
{
  "positive": {
    "template": "Thank you for your wonderful review! We're thrilled to hear about your positive experience.",
    "escalate": false
  },
  "cost_complaint": {
    "template": "We understand your concern about pricing. Please contact us to discuss your concerns.",
    "escalate": false
  },
  "service_quality": {
    "template": "We take all feedback seriously. Please contact us to address your concerns directly.",
    "escalate": true
  }
}
```

### Get Processing Logs
```bash
curl -X GET "http://localhost:8000/v1/logs?limit=10" \
  -H "X-API-Key: your-custom-api-key"
```

## Sample Response

```json
{
  "sentiment": {
    "category": "positive",
    "sub_issues": [],
    "confidence": 0.95
  },
  "generated_response": "Thank you so much for your wonderful review! We're thrilled to hear about your positive experience with our veterinary team. Your kind words mean the world to us!",
  "escalated": false,
  "escalation_details": null,
  "status": "response_generated"
}
```

## Escalation System

The system automatically escalates reviews containing keywords like:
- "pet died", "death", "died", "killed"
- "injury", "injured", "hurt", "harm"
- "negligence", "malpractice"
- "lawsuit", "sue", "attorney", "lawyer"

Escalated reviews:
1. Skip automatic response generation
2. Send detailed email to specified address
3. Log escalation details for manual review

## Integration Options

### Zapier/n8n Integration
Use webhooks to trigger the API endpoints from automation platforms.

### RapidAPI Publishing
The API is designed to be easily published on RapidAPI:
1. Export the OpenAPI schema from `/v1/docs`
2. Upload to RapidAPI marketplace
3. Configure authentication and rate limiting

### AWS Lambda Deployment
The code is serverless-ready:
```python
from mangum import Mangum
handler = Mangum(app)
```

## Security Features

- API key authentication via `X-API-Key` header
- Rate limiting (50 calls per minute)
- PII anonymization before OpenAI processing
- Secure SMTP email configuration
- Input validation with Pydantic models

## Cost Optimization

- Uses GPT-4o-mini for cost-efficient OpenAI calls
- Batch processing reduces API overhead
- In-memory storage eliminates database costs
- Configurable rate limiting prevents abuse

## Troubleshooting

### Common Issues

1. **OpenAI API Error**: Verify `OPENAI_API_KEY` is set correctly
2. **Google API Error**: Check OAuth token and location ID
3. **Email Not Sending**: Verify SMTP configuration and app passwords
4. **Rate Limit Hit**: Wait 1 minute or adjust rate limiting logic

### Logs and Monitoring

Check the processing logs endpoint for debugging:
```bash
curl -X GET "http://localhost:8000/v1/logs" -H "X-API-Key: your-key"
```

## Development

The entire application is contained in `main.py` (under 300 lines) for easy modification and deployment. Key areas for customization:

- **Policies**: Modify `DEFAULT_POLICIES` for different response templates
- **Escalation**: Adjust `ESCALATION_KEYWORDS` for your specific needs
- **Rate Limiting**: Change limits in `rate_limit_check()` function
- **OpenAI Prompts**: Customize prompts in sentiment analysis and response generation

## License

MIT License - Feel free to modify and use for your veterinary clinic needs.
>>>>>>> Incoming (Background Agent changes)

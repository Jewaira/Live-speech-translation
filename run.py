# backend/run.py
import uvicorn
import os

if __name__ == "__main__":
    # Set your OpenAI API key here if needed
    os.environ.setdefault("OPENAI_API_KEY", "YOUR_OPENAI_API_KEY")
    
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )

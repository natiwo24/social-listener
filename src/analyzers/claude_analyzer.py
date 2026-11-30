"""Claude-based analyzer for Social Listener."""

import json
import logging
from typing import Dict
from anthropic import Anthropic

logger = logging.getLogger(__name__)

class ClaudeAnalyzer:
    """Analyzes social media posts and comments using Claude API."""
    
    def __init__(self, api_key: str, model: str = "claude-sonnet-5-5"):
        """Initialize Claude analyzer."""
        self.client = Anthropic(api_key=api_key)
        self.model = model
        logger.info("Claude analyzer initialized")

    def _request_json(self, prompt: str) -> Dict:
        """Request and parse a JSON response, surfacing API and parsing failures."""
        message = self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        return json.loads(message.content[0].text)
    
    def analyze_sentiment(self, text: str) -> Dict:
        """
        Analyze the sentiment of text.
        
        Returns:
            Dict with sentiment and confidence
        """
        result = self._request_json(
            f"""Analyze the sentiment of this text.
            Respond ONLY with a JSON object like: {{"sentiment": "positive", "confidence": 0.95}}

            Text: {text}"""
        )
        if result.get("sentiment") not in {"positive", "neutral", "negative"}:
            raise ValueError("Claude returned an invalid sentiment")
        confidence = result.get("confidence")
        if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            raise ValueError("Claude returned an invalid sentiment confidence")
        return result
    
    def extract_topics(self, text: str) -> Dict:
        """
        Extract topics and keywords from text.
        
        Returns:
            Dict with identified topics and technologies
        """
        result = self._request_json(
            f"""Extract the main topics and technologies discussed.
            Respond ONLY with a JSON object like: {{"topics": ["topic1"], "technologies": ["tech1"]}}

            Text: {text}"""
        )
        if not isinstance(result.get("topics"), list) or not isinstance(result.get("technologies"), list):
            raise ValueError("Claude returned invalid topics")
        return result
    
    def summarize(self, text: str, max_length: int = 200) -> Dict:
        """
        Summarize text content.
        
        Returns:
            Dict with summary
        """
        result = self._request_json(
            f"""Summarize this text in {max_length} characters or less.
            Respond ONLY with a JSON object like: {{"summary": "brief summary"}}

            Text: {text}"""
        )
        if not isinstance(result.get("summary"), str):
            raise ValueError("Claude returned an invalid summary")
        return result
    
    def analyze_full(self, post_data: Dict) -> Dict:
        """
        Perform comprehensive analysis on a post.
        
        Returns:
            Dict with full analysis results
        """
        text = f"{post_data.get('title', '')} {post_data.get('content', '')}"
        
        results = {
            "post_id": post_data.get("id"),
            "sentiment": self.analyze_sentiment(text),
            "topics": self.extract_topics(text),
            "summary": self.summarize(text),
        }
        
        return results

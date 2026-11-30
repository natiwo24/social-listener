"""Database manager for Social Listener."""

import sqlite3
import logging
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

class DatabaseManager:
    """Manages SQLite database operations for Social Listener."""
    
    def __init__(self, db_path: str = "./data/social_listener.db"):
        """Initialize database manager."""
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_db()
    
    def get_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    
    def init_db(self) -> None:
        """Initialize database schema."""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS posts (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    title TEXT,
                    content TEXT,
                    author TEXT,
                    url TEXT,
                    score INTEGER DEFAULT 0,
                    created_at TIMESTAMP,
                    collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    processed INTEGER DEFAULT 0
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS comments (
                    id TEXT PRIMARY KEY,
                    post_id TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    author TEXT,
                    content TEXT,
                    score INTEGER DEFAULT 0,
                    created_at TIMESTAMP,
                    collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(post_id) REFERENCES posts(id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS analysis_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_id TEXT NOT NULL,
                    analysis_type TEXT NOT NULL,
                    sentiment TEXT,
                    topics TEXT,
                    summary TEXT,
                    raw_analysis TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(post_id) REFERENCES posts(id)
                )
            """)
            conn.commit()
        finally:
            conn.close()
        logger.info("Database initialized successfully")
    
    def insert_post(self, post_data: Dict) -> bool:
        """Insert a post into the database."""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT OR IGNORE INTO posts 
                (id, source, platform, title, content, author, url, score, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                post_data.get("id"),
                post_data.get("source"),
                post_data.get("platform"),
                post_data.get("title"),
                post_data.get("content"),
                post_data.get("author"),
                post_data.get("url"),
                post_data.get("score", 0),
                post_data.get("created_at"),
            ))
            
            conn.commit()
            return cursor.rowcount == 1
        finally:
            conn.close()
    
    def get_unprocessed_posts(self, limit: int = 10) -> List[Dict]:
        """Get unprocessed posts from database."""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT * FROM posts WHERE processed = 0 LIMIT ?
            """, (limit,))
            
            posts = [dict(row) for row in cursor.fetchall()]
            return posts
        finally:
            conn.close()
    
    def mark_post_processed(self, post_id: str) -> bool:
        """Mark a post as processed."""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            
            cursor.execute("UPDATE posts SET processed = 1 WHERE id = ?", (post_id,))
            
            conn.commit()
            return cursor.rowcount == 1
        finally:
            conn.close()
    
    def insert_analysis(self, analysis_data: Dict) -> bool:
        """Insert analysis results into database."""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO analysis_results 
                (post_id, analysis_type, sentiment, topics, summary, raw_analysis)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                analysis_data.get("post_id"),
                analysis_data.get("analysis_type"),
                analysis_data.get("sentiment"),
                analysis_data.get("topics"),
                analysis_data.get("summary"),
                analysis_data.get("raw_analysis"),
            ))
            
            conn.commit()
            return True
        finally:
            conn.close()

    def save_analysis_and_mark_processed(self, analysis_data: Dict) -> None:
        """Store an analysis and mark its post processed in one transaction."""
        conn = self.get_connection()
        try:
            with conn:
                conn.execute("""
                    INSERT INTO analysis_results
                    (post_id, analysis_type, sentiment, topics, summary, raw_analysis)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    analysis_data["post_id"],
                    analysis_data["analysis_type"],
                    analysis_data.get("sentiment"),
                    analysis_data.get("topics"),
                    analysis_data.get("summary"),
                    analysis_data.get("raw_analysis"),
                ))
                cursor = conn.execute(
                    "UPDATE posts SET processed = 1 WHERE id = ?",
                    (analysis_data["post_id"],),
                )
                if cursor.rowcount != 1:
                    raise ValueError(f"Post not found: {analysis_data['post_id']}")
        finally:
            conn.close()

    def get_report_rows(self, since: Optional[str] = None) -> List[Dict]:
        """Return posts and their latest analysis for reporting and export."""
        conn = self.get_connection()
        try:
            query = """
                SELECT p.id, p.platform, p.source, p.title, p.content, p.author,
                       p.url, p.score, p.created_at, p.collected_at, p.processed,
                       a.sentiment, a.topics, a.summary, a.raw_analysis,
                       a.created_at AS analyzed_at
                FROM posts AS p
                LEFT JOIN analysis_results AS a
                    ON a.id = (
                        SELECT MAX(latest.id)
                        FROM analysis_results AS latest
                        WHERE latest.post_id = p.id
                    )
            """
            params = ()
            if since is not None:
                query += " WHERE p.collected_at >= ?"
                params = (since,)
            query += " ORDER BY p.collected_at DESC, p.id"
            return [dict(row) for row in conn.execute(query, params).fetchall()]
        finally:
            conn.close()

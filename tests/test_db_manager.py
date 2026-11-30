"""Tests for database manager."""

import unittest
import tempfile
import os
import sqlite3
from src.database.db_manager import DatabaseManager

class TestDatabaseManager(unittest.TestCase):
    """Test cases for DatabaseManager."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.test_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        self.test_db.close()
        self.db = DatabaseManager(self.test_db.name)
    
    def tearDown(self):
        """Clean up test fixtures."""
        if os.path.exists(self.test_db.name):
            os.unlink(self.test_db.name)
    
    def test_database_initialization(self):
        """Test that database initializes correctly."""
        self.assertTrue(os.path.exists(self.test_db.name))
    
    def test_insert_post(self):
        """Test inserting a post."""
        post_data = {
            "id": "test_post_1",
            "platform": "reddit",
            "source": "python",
            "title": "Test Post",
            "content": "This is a test post",
            "author": "testuser",
            "score": 10,
            "created_at": "2025-01-18T10:00:00"
        }
        
        result = self.db.insert_post(post_data)
        self.assertTrue(result)
        self.assertFalse(self.db.insert_post(post_data))
    
    def test_get_unprocessed_posts(self):
        """Test retrieving unprocessed posts."""
        post_data = {
            "id": "test_post_2",
            "platform": "reddit",
            "source": "python",
            "title": "Test Post 2",
            "content": "This is another test post",
            "author": "testuser",
            "score": 20,
            "created_at": "2025-01-18T11:00:00"
        }
        
        self.db.insert_post(post_data)
        posts = self.db.get_unprocessed_posts(limit=10)
        
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["id"], "test_post_2")
    
    def test_mark_post_processed(self):
        """Test marking a post as processed."""
        post_data = {
            "id": "test_post_3",
            "platform": "reddit",
            "source": "python",
            "title": "Test Post 3",
            "content": "Test content",
            "author": "testuser",
            "score": 30,
            "created_at": "2025-01-18T12:00:00"
        }
        
        self.db.insert_post(post_data)
        result = self.db.mark_post_processed("test_post_3")
        
        self.assertTrue(result)
        posts = self.db.get_unprocessed_posts(limit=10)
        self.assertEqual(len(posts), 0)

    def test_analysis_and_processed_flag_commit_together(self):
        post_data = {
            "id": "test_atomic",
            "platform": "reddit",
            "source": "python",
            "title": "Atomic save",
        }
        self.db.insert_post(post_data)

        self.db.save_analysis_and_mark_processed({
            "post_id": "test_atomic",
            "analysis_type": "full",
            "sentiment": "positive",
            "topics": "python",
            "summary": "A test post",
        })

        self.assertEqual(self.db.get_unprocessed_posts(), [])
        self.assertEqual(len(self.db.get_report_rows()), 1)

    def test_failed_analysis_does_not_create_partial_result(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.save_analysis_and_mark_processed({
                "post_id": "missing_post",
                "analysis_type": "full",
                "sentiment": "positive",
            })

        connection = self.db.get_connection()
        try:
            count = connection.execute("SELECT COUNT(*) FROM analysis_results").fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(count, 0)

if __name__ == "__main__":
    unittest.main()

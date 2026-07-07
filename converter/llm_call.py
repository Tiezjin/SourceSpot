

import os, logging
from pathlib import Path
from openai import OpenAI

logger = logging.getLogger(__name__)

# For type checking without circular dependency
try:
    from .config import ConverterConfig
except ImportError:
    class ConverterConfig: pass 


class LLMAssistant:
    """A class to handle AI assistance tasks."""
    def __init__(self, config: ConverterConfig):
        self.config = config
         
        self.client = OpenAI(
            api_key = self._validate_api_key(),
            base_url="https://api.deepseek.com"
            )
        
    def _validate_api_key(self)-> str:
        """validate the api key"""
        api_key = self.config.llm_key or os.environ.get('DEEPSEEK_API_KEY')
        if not api_key:
            logger.critical("LLM API key is missing. Cannot proceed with LLM tasks.")
            raise ValueError("LLM API key is required but not found in config or environment.")
        else:
            return api_key

    @staticmethod
    def _get_system_prompt() -> str:
        """Return the system prompt for the LLM."""
        skills_path = Path(__file__).parent.parent / "skills" / "clean_text.md"
        skill_content = skills_path.read_text(encoding="utf-8")
        return skill_content

    def api_call(self, input_text: str, task_id: int):
        """Make an API call to the DeepSeek LLM with the provided input text."""
        
        if not input_text:
            logger.error(f"Task {task_id} received empty input text.")
            # Return gracefully to allow other threads to continue
            return task_id, None
        
        user_prompt = input_text
        system_prompt = self._get_system_prompt()
        logger.info(f"Processing task {task_id} currently and the number of characters is {len(user_prompt)}!")
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
            ]
        
        try:
            logger.info("⏳ Submitting task to DeepSeek API...")
            response = self.client.chat.completions.create(
                model="deepseek-v4-flash",
                messages=messages,
                temperature=0,
                max_tokens=384000 # 8192
            )
            return task_id, response.choices[0].message.content
        except Exception as e:
            logger.error(f"❌ An API or writing error occurred: {e}")
            return task_id, None

    def chunk_text(self, pages_list: list[str], max_input_tokens=6000):
        "a simple way to let each part of text sent to llm api not over 6000 tokens"
        chunks = []
        current_chunk = []
        current_chars = 0
        max_chars = 2 * max_input_tokens  # 12000
        
        for page in pages_list:
            page_chars = len(page)
            
            # Handle single pages that exceed limit
            if page_chars > max_chars: # rarely in current situation
                if current_chunk:
                    chunks.append('\n\n'.join(current_chunk))
                    current_chunk = []
                    current_chars = 0
                # Add oversized page as its own chunk
                chunks.append(page)
            elif current_chars + page_chars > max_chars and current_chunk:
                chunks.append('\n\n'.join(current_chunk))
                current_chunk = [page]
                current_chars = page_chars
            else:
                current_chunk.append(page)
                current_chars += page_chars
        
        if current_chunk:
            chunks.append('\n\n'.join(current_chunk))

        logger.info(f"Finished chunking. Total {len(chunks)} chunks prepared.")
        return chunks




"""
create a class to manage all configurations
"""

import logging

from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

class ConverterConfig:
    def __init__(self, file_path: str, **kwargs: Any):
        
        # file paths
        self.file_path = Path(file_path)
        self.pdf_path_list = []  # Always exists, even if empty

        if self.file_path.is_file() and self.file_path.suffix.lower() == '.pdf':
            self.pdf_path_list = [self.file_path]
        elif self.file_path.is_dir():
            self.pdf_path_list = list(self.file_path.glob('*.pdf'))
            
        if not self.pdf_path_list:
            raise ValueError(f"No PDF files found in directory: {self.file_path}")

        output_dir_str = kwargs.get('output_dir')
        if output_dir_str is not None:
            self.output_dir = Path(output_dir_str)
        else:
            self.output_dir = None

        # book page handling
        self.start_printed_page = self._validate_positive_int(kwargs.get('start_printed_page', 1), 'start_printed_page')
        self.page_range = kwargs.get("page_range", None)

        # flags
        self.ocr_needed = kwargs.get('ocr_needed', False)
        self.llm_needed = kwargs.get('llm_needed', False)
        self.img_needed = kwargs.get('img_needed', False)

        # tesseract settings
        self.lang = kwargs.get('lang', 'eng+deu')
        self.tesseract_cmd = kwargs.get('tesseract_cmd', None)

        # llm settings
        self.llm_key = kwargs.get('llm_key', None)

        # Performance settings
        self.max_workers: int = self._validate_positive_int(kwargs.get('max_workers', 4), 'max_workers')



    def _validate_positive_int(self, value: Any, name: str) -> int:
        """Helper to ensure a configuration value is a positive integer."""
        try:
            integer_value = int(value)
            if integer_value <= 0:
                raise ValueError(f"'{name}' must be a positive integer...")
            return integer_value
        except (ValueError, TypeError) as e:
            raise TypeError(f"Invalid value for '{name}'...")
    
    def log_config(self, logger: logging.Logger):
        """Logs the final configuration state using the provided logger."""
        logger.info("-" * 50)
        logger.info("Configuration Summary")
        logger.info("-" * 50)
        logger.info(f"File Path:         {self.file_path}")
        logger.info(f"Output Dir:       {self.output_dir if self.output_dir else 'None (Same as input)'}")
        logger.info(f"Page Range:       {self.page_range if self.page_range else 'All Pages'}")
        logger.info(f"OCR Status:       {'ON' if self.ocr_needed else 'OFF'} (Lang: {self.lang})")
        logger.info(f"LLM Status:       {'ON' if self.llm_needed else 'OFF'}")
        logger.info(f"Start Printed Page:{self.start_printed_page}")
        logger.info(f"Image Extraction: {'ON' if self.img_needed else 'OFF'}")
        logger.info(f"Max Workers:      {self.max_workers}")
        logger.info("-" * 50)

    def __repr__(self) -> str:
        """Provides a helpful representation for debugging."""
        ocr_status = "ON" if self.ocr_needed else "OFF"
        llm_status = "ON" if self.llm_needed else "OFF"
        
        return (
            f"Config(\n"
            f"  Path: {self.file_path.name},\n"
            f"  Output Dir: {self.output_dir},\n"
            f"  OCR: {ocr_status} (Lang: {self.lang}),\n"
            f"  LLM: {llm_status},\n"
            f"  Page Range: {self.page_range},\n"
            f"  Image Extraction: {self.img_needed},\n"
            f"  Start Page: {self.start_printed_page},\n"
            f"  Max Workers: {self.max_workers},\n"
            f")"
        )
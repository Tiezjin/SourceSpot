


import io, re, os, logging
import pytesseract, fitz

from PIL import Image, ImageEnhance
from typing import Tuple, Optional

logger = logging.getLogger(__name__)

# For type checking without circular dependency
try:
    from .config import ConverterConfig
except ImportError:
    class ConverterConfig: pass 

class PDFpageProcessor:
    """
    Handles all page-level data transformation (OCR, extraction). 
    Each worker function must open and close the PDF document locally.
    """
    _tesseract_configured = False # Class variable for global state
    
    def __init__(self, config: ConverterConfig):
        self.config = config
        
    @classmethod
    def configure_tesseract(cls, tesseract_cmd: Optional[str]):
        """
        [GLOBAL SETUP] Sets the global Tesseract command path once.
        """
        if cls._tesseract_configured:
            return
        
        tesseract_path = tesseract_cmd or os.getenv('TESSERACT_CMD') or r'C:\Program Files\Tesseract-OCR\tesseract.exe'
            
        try:
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
            pytesseract.get_tesseract_version()
            logger.info(f"[Tool Setup] Tesseract configured: {tesseract_path}")
            cls._tesseract_configured = True
        except Exception as e:
            logger.critical(f"Tesseract executable not found or non-functional at '{tesseract_path}'.")
            raise RuntimeError("FATAL ERROR: Tesseract executable not found or non-functional. ") from e

    def get_total_pages(self) -> int:
        """Open PDF once, get total pages, close immediately."""
        with fitz.open(self.config.pdf_path) as doc:
            return len(doc)
        
    def open_pdf(self) -> fitz.Document:
        """Open and return the PDF document."""
        return fitz.open(self.config.pdf_path)

    @staticmethod
    def _process_image(image: Image.Image) -> Image.Image:
        """improve image quality to increase ocr quality"""
        try:
            if image.mode != "L":
                image = image.convert('L')
            enhancer = ImageEnhance.Contrast(image)
            # 1.0 is the original image. > 1.0 increases contrast (e.g., 1.5, 2.0, 3.0).
            image = enhancer.enhance(2.0)
            return image
        except Exception as e:
            logger.warning(f"❌ An error occurred: {e}")
            return image                


    def process_page(self, index_num: int, total_pages: int, share_doc: fitz. Document=None) -> Tuple[int, Optional[str]]:
        """
        The worker function: opens PDF, processes page, closes PDF. 
        This is safe for ProcessPoolExecutor.
        """
        text = None        
            
        try:
            if self.config.ocr_needed:
                with fitz.open(self.config.pdf_path) as doc:
                    page = doc.load_page(index_num)
                    logger.debug(f"Processing ocr page {index_num + 1} in a total of {total_pages} pages...")
                    
                    matrix = fitz.Matrix(300/72, 300/72)
                    pix = page.get_pixmap(matrix=matrix)
                    img_data = pix.tobytes("png")
                    image = Image.open(io.BytesIO(img_data))
                    image_processed = PDFpageProcessor._process_image(image)
                    text = pytesseract.image_to_string(image_processed, lang=self.config.lang)
            else:
                if share_doc is None:
                    raise RuntimeError("share_doc required for non-OCR mode")
                page = share_doc.load_page(index_num)
                logger.debug(f"Extracting directly from page {index_num + 1} in a total of {total_pages} pages...")
                text = page.get_text()
        except Exception as e:
            logger.error(f"Error on page {index_num + 1}: {e}")
            return index_num, None


        if not text or not text.strip():
            logger.warning(f"Warning: No text found on page {index_num + 1}.")
            return index_num, None
 
        text = text.replace('\r\n', '\n').replace('\r', '\n')        
              
        text = re.sub(r'''
                (?<![.:?!])    # NEGATIVE LOOKBEHIND: Not preceded by sentence-ending punctuation
                \n             # Match a single newline character
                (?!\n)         # NEGATIVE LOOKAHEAD: Not followed by another newline
            ''', ' ', text, flags=re.VERBOSE)
            
        # 3. Collapse multiple remaining newlines (paragraph breaks) into a standard double newline
        text = re.sub(r'\n{2,}', '\n\n', text)
    
        return index_num, text.strip()
 
    def parse_page_range(self, page_range_str: str, total_pages: int) -> list[int]:
        if not page_range_str:
            return list(range(total_pages))

        pages = set()
        for part in page_range_str.split(','):
            part = part.strip()
            if '-' in part:
                start, end = part.split('-', 1)
                pages.update(range(int(start), int(end) + 1))
            else:
                pages.add(int(part))

        # convert to 0-based and clip to PDF length
        return sorted([p - 1 for p in pages if 1 <= p <= total_pages])









 
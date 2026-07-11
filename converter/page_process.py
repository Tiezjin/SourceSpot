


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
        self.pdf_path = None

    def set_pdf_path(self, path):
        """Set the PDF path. Called by external classes."""
        self.pdf_path = path
        return self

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
        with fitz.open(self.pdf_path) as doc:
            return len(doc)
        
    def open_pdf(self) -> fitz.Document:
        """Open and return the PDF document."""
        return fitz.open(self.pdf_path)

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


    def process_page(self, index_num: int, total_pages: int, share_doc: fitz. Document=None) -> dict:
        """
        The worker function: opens PDF, processes page, closes PDF. 
        This is safe for ProcessPoolExecutor.
        """
        text = None   
        image_list = []
        image_data = []     
            
        try:
            if self.config.ocr_needed:
                with fitz.open(self.pdf_path) as doc:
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
                text = page.get_text(flags=4)

                # extract images
                if self.config.img_needed:  
                    image_list = page.get_images()
                    image_references = []
                    if image_list:

                        for img_index, img in enumerate(image_list):
                            xref = img[0]
                            base_image = share_doc.extract_image(xref)
                            image_bytes = base_image["image"]
                            image_ext = base_image["ext"]
                            image_references.append(f"[{index_num}_Image {img_index + 1}: {len(image_bytes)} bytes, .{image_ext}]")
                            image_data.append({
                            'index': img_index,
                            'bytes': image_bytes,
                            'ext': image_ext,
                                })
                            

                    if image_references:
                        text += "\n\n" + "\n\n".join(image_references)

        except Exception as e:
            logger.error(f"Error on page {index_num + 1}: {e}")
            return {'index_num': index_num, 'text': None, 'images': image_data}


        if not text or not text.strip():
            logger.warning(f"Warning: No text found on page {index_num + 1}.")
            return {'index_num': index_num, 'text': None, 'images': image_data}
 
        text = text.replace('\r\n', '\n').replace('\r', '\n')        

        text = re.sub(r'[ \t]+\n', '\n', text) # Remove spaces BEFORE a newline
        text = re.sub(r'\n[ \t]+', '\n', text) # Remove spaces AFTER a newline        
        text = re.sub(r'([-\u00ad])\n', r'', text)   # remove soft hyphenated line breaks   
        text = re.sub(r'(?<![.!*?])\n', r' ', text)    
        text = re.sub(r'\n{2,}', '\n\n', text)
        text = text.strip()

        return {
            'index_num' : index_num, 
            'text': text,
            'images': image_data
            }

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

    










 
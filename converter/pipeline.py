"""Module to orchestrate pdf and llm calls, mainly for input and ouput functions"""

import time, logging
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed

from tqdm import tqdm

from .config import ConverterConfig
from .page_process import PDFpageProcessor
from .llm_call import LLMAssistant

logger = logging.getLogger(__name__)

class DocumentPipeline:
    """Class to handle PDF processing and OCR in a parallel manner."""
    def __init__(self, config: ConverterConfig):
        self.config = config
        self.processor = PDFpageProcessor(config)
        self.llm_assistant = LLMAssistant(config) if config.llm_needed else None



    def _setup_path(self):
        """Validate and set up file paths."""
        if not self.pdf_path.exists():
            logger.critical(f"The file '{self.pdf_path}' does not exist.")
            raise FileNotFoundError(f"The file '{self.pdf_path}' does not exist.")
        
        # Determine output file suffix based on processing type
        if self.config.llm_needed:
            if self.config.ocr_needed:
                suffix = '_ocr_llm.md'
            else:
                suffix = '_llm.md'
        elif self.config.ocr_needed:
            suffix = '_ocr.md'
        else:
            suffix = '_extr.md'

        if self.config.output_dir:
            self.config.output_dir.mkdir(parents=True, exist_ok=True)
            self.output_md_path = self.config.output_dir / (self.config.pdf_path.stem + suffix)
        else:
            self.output_md_path = self.pdf_path.parent / (self.pdf_path.stem + suffix)

    
    def _write_image(self, image_bytes: bytes, image_ext: str, index_num: int, img_index: int) -> str:
        """Write image bytes to the assets directory and return the image reference string."""
        assets_dir = self.output_md_path.parent / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        image_path = assets_dir / f"{index_num}_image_{img_index + 1}.{image_ext}"
        try:
            with open(image_path, "wb") as img_file:
                img_file.write(image_bytes)
            
        except IOError as e:
            logger.error(f"Error writing image {index_num}_Image {img_index + 1}: {e}")


    def _write_output(self, text_pages: list):
        """Write the processed text to the output Markdown file."""
        try:
            with open(self.output_md_path, 'w', encoding='utf-8') as f:
                f.write("".join(text_pages))
                logger.info(f"Successfully extracted text from {len(text_pages)} pages/blocks.")
                logger.info(f"Output saved to: {self.output_md_path}")
        except IOError as e:
            logger.error(f"Error writing to output file: {e}")


    @staticmethod
    def _worker_initializer(config):
        """
        Runs once per subprocess.
        Sets up logging and configures Tesseract.
        """
        
        PDFpageProcessor.configure_tesseract(config.tesseract_cmd)
            
    def run_operations(self):
        for pdf_path in self.config.pdf_path_list:
            self.pdf_path = pdf_path
            self._setup_path()
            self.processor.set_pdf_path(pdf_path)
            self._run_operation()        
            
    def _run_operation(self):
        start_time = time.time()
        logger.info(f"Starting file processing for: {self.pdf_path}")
                
        total_pages = self.processor.get_total_pages()
        if self.config.page_range:
            selected_pages: list[int] = self.processor.parse_page_range(self.config.page_range, total_pages)
            logger.info(f"Processing specified page range: {self.config.page_range} -> index-pages {selected_pages}")
        else:
            selected_pages: list[int] = list(range(total_pages))

        first_page_pdf_index = selected_pages[0] # get the first page pdf index beginnign with 0

        if self.config.ocr_needed:           
            Executor = ProcessPoolExecutor
            share_doc = None
            logger.info(f"Using ProcessPoolExecutor for CPU-bound tasks")
            executor_args = {
                    "max_workers": self.config.max_workers,
                    "initializer": DocumentPipeline._worker_initializer,
                    "initargs": (self.config,),
                }
        else: 
            Executor = ThreadPoolExecutor
            share_doc = self.processor.open_pdf()
            logger.info(f"Using ThreadPoolExecutor for I/O-bound tasks")
            executor_args = {"max_workers": self.config.max_workers}
        
        full_pages: list[tuple[int, str]] = []  # tuple of (index_num, text)

        with Executor(**executor_args) as executor:
        # Submit tasks for each page
            future_to_page = {
                executor.submit(self.processor.process_page, i, len(selected_pages), share_doc): i
                for i in selected_pages
            }
            # Collect results in order

            for future in tqdm(as_completed(future_to_page), total=len(future_to_page), desc="Processing pdf pages"):
                page_index = future_to_page[future]  # get page number from the dict
                try:
                    result = future.result()
                    if not result or not isinstance(result, dict):
                        continue
                    index_num = result['index_num']
                    text = result['text']
                    image_data = result['images']
                    if text:
                        full_pages.append((index_num, text))
                    if image_data:
                        for img in image_data:
                            self._write_image(img['bytes'], img['ext'], index_num, img['index'])
                except Exception as e:
                    logger.error(f"❌ Error processing page {page_index + 1}: {e}")


       # close the pdf file opened in thread
        if share_doc:
            share_doc.close()
            logger.info("Closed shared PDF document.")

        full_pages.sort(key=lambda x: x[0])
        text_pages: list[str] = [
            f"\n\n<!-- {self.config.start_printed_page - first_page_pdf_index + index_num} -->\n\n{text}"
            for index_num, text in full_pages
        ] # add printed page number according to the real position in pdf when selecting page range starting not at index 0
        
        #--------------------------------------------------------
        # llm processing if needed
        if self.config.llm_needed and self.llm_assistant:
            logger.info(f"Starting LLM processing on {len(text_pages)} pages...")
            full_corrected_texts: list[tuple[int, str]] = []
            failed_pages: list[int] = []
            # chunked_textpages: list[str] = self.llm_assistant.chunk_text(text_pages)
            with ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
                future_to_page = {
                    executor.submit(self.llm_assistant.api_call, chunked_text, i): i
                    for i, chunked_text in enumerate(text_pages, start=1)
            }                

            for future in tqdm(as_completed(future_to_page), total=len(future_to_page), desc="LLM Processing pages"):
                task_num = future_to_page[future]
                try:
                    task_id, text = future.result()
                    if text:
                        full_corrected_texts.append((task_id, text))
                    else:
                        failed_pages.append(task_num)                    
                except Exception as e:
                    logger.error(f"❌ An error occurred during page processing on page {task_num}: {e}")
                    failed_pages.append(task_num)

            full_corrected_texts.sort(key=lambda x: x[0])
            chunked_texts = [text.strip() for _, text in full_corrected_texts]
            self._write_output(chunked_texts) 
            if failed_pages:
                print(f"Failed pages: {failed_pages}")
             
        else:            
            self._write_output(text_pages)
        
        # Report processing time
        logger.info(f"Total processing time taken: {time.time() - start_time:.2f} seconds.")

    







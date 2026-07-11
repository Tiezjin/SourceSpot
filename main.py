
import argparse, sys, logging

from pathlib import Path
from datetime import datetime

from converter.pipeline import DocumentPipeline
from converter.config import ConverterConfig
from converter.logger_setting import setup_logging



def main():
    """Parses command line arguments and calls the OCR function."""

    parser = argparse.ArgumentParser(
        description="Extracts text from PDF pages, outputting Markdown.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        'file_path',
        type=str,
        help='The file path to the input PDF document.'
    )
    parser.add_argument(
        '--output-dir',
        type=str,
        default=None,
        help='The directory path to save the output files.'
    )
    parser.add_argument(
        '--lang',
        type=str,
        default='eng+deu',
        help='Tesseract language codes (e.g., "eng" or "eng+deu").\nMust have corresponding .traineddata installed.'
    )
    parser.add_argument(
        '--start',
        type=int,
        default=1,
        help='The starting printed page number for the document (e.g., if the first PDF page is labeled "5"), default is 1.'
    )
    parser.add_argument(
        '--page',
        type=str,
        default=None,
        help='Specify page ranges to process (e.g., "1-3,5,7-9"). Default is all pages.'
    )
    parser.add_argument(
        '--ocr-needed',
        action='store_true',
        help='Flag to indicate if OCR is needed. If not set, attempts to extract text directly from PDF without OCR.'
    )
    parser.add_argument(
        '--tesseract-cmd',
        type=str,
        default=None,
        help='Path to the Tesseract OCR executable.'
    )
    parser.add_argument(
        '--llm-needed',
        action='store_true',
        help='Flag to indicate if LLM processing is needed. If not set, attempts to extract text directly from PDF without LLM.'
    )
    parser.add_argument(
        '--img-needed',
        action='store_true',
        help='Flag to indicate if image extraction is needed. If set, images will be extracted from the PDF.'
    )
    parser.add_argument(
        '--llm-key',
        type=str,
        default=None,
        help='The Api-key of LLM model to use for processing text.'
    )
    parser.add_argument(
        '--max-workers',
        type=int,
        default=4,
        help='Maximum number of concurrent workers for parallel processing. Default is 4.'
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose output (INFO level). Default is WARNING level.'
    )

    try:
        args = parser.parse_args()

        config = ConverterConfig(
            file_path=args.file_path,
            output_dir=args.output_dir,
            lang=args.lang,
            start_printed_page=args.start,
            page_range=args.page,
            ocr_needed=args.ocr_needed,
            tesseract_cmd=args.tesseract_cmd,
            llm_needed=args.llm_needed,
            img_needed=args.img_needed,
            llm_key=args.llm_key,
            max_workers=args.max_workers

        )

        log_file = None
        if args.verbose:
            log_dir = Path(__file__).parent / "logs"
            log_dir.mkdir(exist_ok=True)
            log_file = log_dir / f"{Path(args.file_path).stem}_{datetime.now():%Y%m%d_%H%M%S}.log"

        setup_logging(log_file=log_file, verbose=args.verbose)   

        logger = logging.getLogger("App")
        config.log_config(logger)        
        
        pipeline = DocumentPipeline(config)
        pipeline.run_operations()

    except (ValueError, TypeError, FileNotFoundError) as e:
        # This catches errors like invalid max_workers or a missing PDF file.
        logger.critical(f"❌ APPLICATION FAILED TO START due to a fatal setup error.")
        logger.critical(f"Error Details: {e}")
        sys.exit(1)
    except Exception as e:
        # Catch any other unexpected critical runtime error
        logger.critical(f"❌ UNEXPECTED CRITICAL ERROR during application runtime: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
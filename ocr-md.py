

import os, io, time, re, argparse
import pytesseract, fitz
from pathlib import Path
from PIL import Image
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed


def process_page(page, index_num, total_pages, lang, matrix, ocr_needed):
    """Process a single PDF page: render to image and perform OCR."""
    print(f"Processing page {index_num + 1} / {total_pages}...")

    if ocr_needed is True:
        try:
            # Render page to Pixmap and convert to PIL Image
            pix = page.get_pixmap(matrix=matrix)
            img_data = pix.tobytes("png")
            image = Image.open(io.BytesIO(img_data))

            # Perform OCR
            text = pytesseract.image_to_string(image, lang=lang)

        except pytesseract.TesseractNotFoundError:
            print(f"\nFATAL ERROR: Tesseract OCR engine is not found on page {index_num + 1}.")
            print("Please ensure Tesseract is installed and its path is correctly configured.")
            return index_num, None
        except Exception as e:
            print(f"Error during OCR on page {index_num + 1}: {e}")
            return index_num, None

    else:
        try:
            text = page.get_text() 
            if not text.strip():
                print(f"Warning: No text extracted from page {index_num + 1} using get_text()")
                return index_num, None
        except Exception as e:
            print(f"Error extracting text from page {index_num + 1}: {e}")
            return index_num, None

    # Clean text
    text = re.sub(r'(\n\s*){2,}', r'[PARAGRAPH_BREAK]', text)
    text = text.replace('\n', ' ')
    text = text.replace('[PARAGRAPH_BREAK]', '\n\n')
    return index_num, text.strip()


def ocr_pdf_to_md(pdf_path, lang='eng+deu', start_printed_page=1, output_txt_path=None, ocr_needed=False, max_workers=4):
    """
    Performs OCR on all pages of a PDF using PyMuPDF and Tesseract, with parallel processing.

    Args:
        pdf_path (str): Path to the input PDF file.
        lang (str): Tesseract language codes (e.g., 'eng' or 'eng+deu').
        start_page (int): Starting page number (1-indexed). Default is 1.
        output_txt_path (str, optional): Path for the output Markdown file.
        max_workers (int): Maximum number of concurrent workers. Default is 4.
    """
    start_time = time.time()

    # Set Tesseract executable path
    tesseract_path = os.getenv('TESSERACT_CMD', r'C:\Program Files\Tesseract-OCR\tesseract.exe')
    try:
        pytesseract.pytesseract.tesseract_cmd = tesseract_path
    except Exception:
        print("Warning: Could not set Tesseract command path. Ensure Tesseract is installed and accessible.")

    # Validate PDF path
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        print(f"Error: The file '{pdf_path}' does not exist.")
        return

    print(f"Starting OCR process for: {pdf_path}")
    full_text = []

    # Open PDF document
    try:
        document = fitz.open(pdf_path)
    except fitz.FileNotFoundError:
        print(f"Error: The file '{pdf_path}' was not found.")
        return
    except Exception as e:
        print(f"Error opening PDF document: {e}")
        return

    # Set matrix for high-resolution rendering (300 DPI)
    matrix = fitz.Matrix(300/72, 300/72)
    total_pages = len(document)
    print(f"Total pages in document: {total_pages}")

    # choose the suitable executor
    if ocr_needed:
        Executor = ProcessPoolExecutor 
        print("Using ProcessPoolExecutor for CPU-bound OCR.")
    else:
        Executor = ThreadPoolExecutor
        print("Using ThreadPoolExecutor for I/O-bound text extraction.")

    # Process pages in parallel using ThreadPoolExecutor
    with Executor(max_workers=max_workers) as executor:
        # Submit tasks for each page
        future_to_page = {
            executor.submit(process_page, document.load_page(i), i, total_pages, lang, matrix, ocr_needed): i
            for i in range(len(document))
        }
        # Collect results in order
        for future in as_completed(future_to_page):
            index_num, text = future.result()
            if text:
                full_text.append((index_num, f"\n\n%% {start_printed_page + index_num} %%\n\n{text}"))

    document.close()

    # Sort results by page number to ensure correct order
    full_text.sort(key=lambda x: x[0])
    full_text = [text for _, text in full_text]

    # Write output to Markdown file
    output_txt_path = output_txt_path or (os.path.splitext(pdf_path)[0] + '_ocr.md')
    try:
        with open(output_txt_path, 'w', encoding='utf-8') as f:
            f.write("".join(full_text))
        print(f"\nSuccessfully extracted text from {len(full_text)} pages.")
        print(f"Output saved to: {os.path.abspath(output_txt_path)}")
    except IOError as e:
        print(f"Error writing to output file: {e}")

    # Report processing time
    elapse_time = time.time() - start_time
    print(f"Total time taken: {elapse_time:.2f} seconds.")


def main():
    """Parses command line arguments and calls the OCR function."""
    parser = argparse.ArgumentParser(
        description="Extracts text from PDF pages, outputting Markdown.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        'pdf_path',
        type=str,
        help='The file path to the input PDF document.'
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
        '--output',
        type=str,
        default=None,
        help='The file path for the output Markdown (.md) file.\nDefault derived from input PDF name (e.g., input.pdf -> input_ocr.md).'
    )
    parser.add_argument(
        '--ocr-needed',
        action='store_true',
        help='Flag to indicate if OCR is needed. If not set, attempts to extract text directly from PDF without OCR.'
    )
    parser.add_argument(
        '--max-workers',
        type=int,
        default=4,
        help='Maximum number of concurrent workers for parallel processing. Default is 4.'
    )

    args = parser.parse_args()

    ocr_pdf_to_md(
        pdf_path=args.pdf_path,
        lang=args.lang,
        start_printed_page=args.start,
        output_txt_path=args.output,
        ocr_needed=args.ocr_needed,
        max_workers=args.max_workers
    )


if __name__ == "__main__":
    main()
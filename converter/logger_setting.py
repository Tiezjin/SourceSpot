"""create a logger to manage output"""

import logging
import sys

def setup_logging(log_file: str = None, verbose: bool = False) -> logging.Logger:
    """
    Creates a logger instance.
    - name: usually __name__ of module
    - log_file: optional path to save logs
    """
    logger = logging.getLogger()

    if verbose:
        level = logging.DEBUG
        fmt = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    else:
        level = logging.INFO
        fmt = '%(message)s'  

    logger.setLevel(level)
    formatter = logging.Formatter(fmt)

    # CRITICAL: Prevent adding handlers multiple times in case of re-import/call
    if logger.handlers:
        for handler in logger.handlers:
            logger.removeHandler(handler)

    # Stream handler (prints to console)
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(level)
    ch.setFormatter(formatter)
    logger.addHandler(ch)

    # Optional: File handler
    if log_file:
        fh = logging.FileHandler(log_file, encoding='utf-8')
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
        logger.addHandler(fh)

    return logger

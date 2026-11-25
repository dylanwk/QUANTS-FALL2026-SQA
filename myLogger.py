'''
myLogger.py - forensics logger (activity 4.b)

Writes events to forensics.log with a timestamp that includes the time zone.
Never log passwords, usernames or other secret values.
'''
import logging

LOG_FILE = 'forensics.log'


def getLogger():
    logger = logging.getLogger('slikube.forensics')
    if not logger.handlers:
        handler = logging.FileHandler(LOG_FILE, encoding='utf-8')
        handler.setFormatter(logging.Formatter(
            '%(asctime)s | %(levelname)s | %(module)s.%(funcName)s | %(message)s',
            datefmt='%Y-%m-%dT%H:%M:%S%z'))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger

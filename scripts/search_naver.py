#!/usr/bin/env python3
"""Retired entry point: Naver Shopping Search API ended on 2026-07-31."""
import sys

NOTICE = 'https://developers.naver.com/notice/article/32564'
MESSAGE = ('Naver Shopping Search API ended on 2026-07-31. '
           'This command is disabled and makes no network requests. ' + NOTICE)


def search(*args, **kwargs):
    raise RuntimeError(MESSAGE)


def run(*args, **kwargs):
    raise RuntimeError(MESSAGE)


if __name__ == '__main__':
    print(MESSAGE, file=sys.stderr)
    sys.exit(2)

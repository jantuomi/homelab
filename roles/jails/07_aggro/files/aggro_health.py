#!/usr/local/bin/python3
"""Validate the deployed RSS sink's generation timestamp, not item dates."""
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

with urllib.request.urlopen('http://127.0.0.1/aaniwalli', timeout=4) as response:
    body = response.read(2_000_001)
if len(body) > 2_000_000:
    sys.exit(1)
feed = ET.fromstring(body)
if feed.tag != 'rss' or feed.findtext('channel/title') != 'Ääniwalli':
    sys.exit(1)
# Aggro 1.0.0 formats datetime.now() with a literal +0000 suffix.
# Interpret its wall clock in the same jail timezone as the producing process.
last_built = parsedate_to_datetime(feed.findtext('channel/lastBuildDate')).replace(tzinfo=None).timestamp()
if not -60 <= time.time() - last_built <= int(sys.argv[1]):
    sys.exit(1)
print('OK')

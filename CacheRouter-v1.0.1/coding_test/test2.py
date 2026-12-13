# -*- coding: utf-8 -*-
"""
Created on Fri Jul 17 23:13:32 2026

@author: lhc


python ./coding_test/test2.py --title 'Report' --body Content1 Content2 Content3 --footer 'Ending' --output './conding_test/out2.txt'
"""

import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--title", help="Title")
parser.add_argument("--body", nargs="+", help="Body content (multiple words)")
parser.add_argument("--footer", help="Footer")
parser.add_argument("-o", "--output", default="./coding_test/out2.txt")
args = parser.parse_args()

# Assemble text
parts = []
if args.title:
    parts.append(f"Title: {args.title}")
if args.body:
    parts.append("Body: " + " ".join(args.body))
if args.footer:
    parts.append(f"Footer: {args.footer}")
if not parts:
    parts = ["No document"]

output_text = "\n".join(parts)
print(output_text)
with open(args.output, "w", encoding="utf-8") as f:
    f.write(output_text)
    
    
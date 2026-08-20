# -*- coding: utf-8 -*-
"""
Created on Fri Jul 17 23:13:32 2026

@author: lhc
"""

# Define the text to output
text = "Code running test"

# Print to console
print(text)

# Save to the out.txt file in the same directory (relative to root) using UTF-8 encoding
with open("./coding_test/out1.txt", "w", encoding="utf-8") as f:
# with open("out1.txt", "w", encoding="utf-8") as f:
    f.write(text)
    
---
name: file-operator
description: |
  File operator, supports the following operations (specified via --action):
  - list   : List directory contents
  - read   : Read file contents
  - write  : Write to a file (overwrite)
  - append : Append content
  - count  : Count lines/words
  - search : Search for text
  - copy   : Copy a file or directory
  - move   : Move a file or directory
  - delete : Delete a file or directory

  Usage examples:
  --action list --path ./temp
  --action delete --path ./temp/unused.txt --force
  --action read --path ./temp/file.txt

  ⚠️ Key point: --action is a required parameter!
  Security restriction: limited to whitelisted paths (./skills/other/、./temp/, ./generated/, ./coding_test/, /tmp/)
---

# file-operator

## Description
Wraps common file operations so the model can call them directly without writing temporary code with python-executor each time.

## Input Parameters
| Parameter | Type | Required | Description |
|----------|------|----------|-------------|
| --action | String | Yes | Operation type: read/write/append/count/search/list/copy/move/delete |
| Other parameters | See each sub-command | Depends on operation | Different operations have different parameters |

## Sub-command Details

### read - Read a file
| Parameter | Description |
|----------|-------------|
| --path | File path |
| --lines | Number of lines to display (default 50) |
| --full | Display all content |

### write - Write to a file (overwrite)
| Parameter | Description |
|----------|-------------|
| --path | File path |
| --content | Content to write |
| --force | Overwrite an existing file |

### append - Append content
| Parameter | Description |
|----------|-------------|
| --path | File path |
| --content | Content to append |
| --newline | Add a newline after appending |

### count - Count lines/words
| Parameter | Description |
|----------|-------------|
| --path | File path |

### search - Search for text
| Parameter | Description |
|----------|-------------|
| --path | File path |
| --pattern | Search pattern |
| --max-results | Maximum number of results (default 20) |
| --case-sensitive | Case-sensitive |

### list - List a directory
| Parameter | Description |
|----------|-------------|
| --path | Directory path (default: current directory) |
| --max-items | Maximum number of entries to display (default 50) |
| --show-hidden | Show hidden files |

### copy - Copy
| Parameter | Description |
|----------|-------------|
| --source | Source path |
| --dest | Destination path |
| --force | Overwrite the destination |

### move - Move
| Parameter | Description |
|----------|-------------|
| --source | Source path |
| --dest | Destination path |
| --force | Overwrite the destination |

### delete - Delete
| Parameter | Description |
|----------|-------------|
| --path | Path to delete |
| --recursive | Recursively delete a directory |

## Usage Examples

```bash
# Read a file (show first 50 lines)
python scripts/file_operator.py --action read --path ./temp/test.txt

# Read the entire file
python scripts/file_operator.py --action read --path ./temp/test.txt --full

# Write to a file
python scripts/file_operator.py --action write --path ./temp/out.txt --content "Hello World" --force

# Append content
python scripts/file_operator.py --action append --path ./temp/log.txt --content "New log entry" --newline

# Count lines/words
python scripts/file_operator.py --action count --path ./coding_test/test2.py

# Search for text
python scripts/file_operator.py --action search --path ./coding_test/test2.py --pattern "parser"

# List a directory
python scripts/file_operator.py --action list --path ./temp

# Copy a file
python scripts/file_operator.py --action copy --source ./temp/a.txt --dest ./temp/b.txt --force

# Move a file
python scripts/file_operator.py --action move --source ./temp/a.txt --dest ./generated/b.txt --force

# Delete a file
python scripts/file_operator.py --action delete --path ./temp/unused.txt
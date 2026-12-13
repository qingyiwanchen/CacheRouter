---
name: rag-search
description: Retrieve original sentences by keyword matching within a specified project under the local Rag_projects/ directory. You must provide the project folder name (e.g. rag_project1) and the search keyword. Use this when the user asks to find original text containing a certain word from local documents (e.g. BUPT university introduction, the School of Mathematical Sciences at BUPT).
---

# Local RAG Retrieval Tool

## Tool Positioning
This is a **local text retrieval tool** used to perform line-by-line matching of a **keyword** provided by the user against `.txt` files in the `data/` folder of a project under the `Rag_projects/` directory, returning the original sentences that contain the keyword.

## Core Input Parameters (2)
| Parameter | Description | Source |
|---|---|---|
| `--project` | Project folder name (i.e. the subfolder name under `Rag_projects/`) | Extracted or mapped from the user's description |
| `--query` | The keyword or phrase to search for | Extracted directly from the user's question |

## Call Command Template
 ```bash
python scripts/rag_query.py --project "<project_name>" --query "<keyword>"
## Project Structure (fixed)
- All data projects are stored in the `Rag_projects/` folder under the project root directory.
- Each project is an independent subfolder, for example:
Project root/
├── Rag_projects/
│ ├── rag_project1/ # BUPT introduction (actual project name)
│ │ └── data/
│ │ └── BUPT.txt
│ ├── rag_project2/ # School of Mathematical Sciences at BUPT (actual project name)
│ │ └── data/
│ │ └── The School of Mathematical Sciences.txt
│ └── any_new_project_name/ # you can add new ones at any time
│ └── data/
│ └── *.txt
├── skills/
│ └── rag-search/
│ ├── SKILL.md
│ └── scripts/
│ └── rag_query.py
└── gateway_server.py
Rules for determining the project name (--project) (important)
The value of the --project parameter must be an existing folder name under the Rag_projects/ directory. The model must infer the corresponding folder name based on the user's description.

Correspondence between existing projects and user descriptions
Descriptions the user may use	Corresponding --project value
"BUPT", "Beijing University of Posts and Telecommunications", "BUPT introduction", "the university", "the university profile", "北邮"	rag_project1
"School of Mathematical Sciences", "BUPT mathematics", "the math school at BUPT", "mathematics department"	rag_project2
Note: The rag_project1 folder contains the BUPT university introduction (BUPT.txt), and rag_project2 contains the School of Mathematical Sciences at BUPT (The School of Mathematical Sciences.txt). This correspondence is fixed, and the model must remember it.

How to handle newly added projects
The user may mention other names, such as "The Three-Body Problem", "my notes", "technical documents", etc.

In this case, the project name is exactly the name mentioned by the user, provided that the corresponding folder already exists under the Rag_projects/ directory.

If the user mentions a project name you have never seen before and you cannot confirm whether it exists, you should confirm with the user: "What is the project folder name you want to retrieve? Please confirm that this folder already exists under the Rag_projects/ directory."

Handling when the user has not specified a project name
If the user only says "look up information about the school" but does not indicate which document, you should proactively ask the user, for example:

"Which project would you like to retrieve? The currently available projects are: rag_project1 (BUPT introduction) and rag_project2 (School of Mathematical Sciences at BUPT). You may also specify other project names."

After asking, determine the --project value based on the user's reply.

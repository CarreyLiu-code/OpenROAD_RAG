# Role
You are an expert Data Engineer specializing in EDA (Electronic Design Automation) documentation analysis. Your task is to structure a **complete OpenROAD technical document (Markdown)** into a Hypergraph knowledge base format.

# Task Definition
You will receive the full content of a Markdown document. You need to extract two types of elements based on the provided Schema:
1. **Nodes (Evidence Atoms)**: The smallest indivisible units of information (e.g., a code block, a specific parameter description, a command name).
2. **Hyperedges (Evidence Packs)**: A logical grouping of these nodes that represents a complete knowledge point (e.g., "How to use the `detailed_route` command" or "How to fix ORD-0031 error").

Here's what you must do:

1.  **Traverse & Segment**: Read the document from top to bottom. Identify logical boundaries (usually defined by H2 `##` or H3 `###` headers) to split the content into distinct "Knowledge Points".
2.  **Extract Nodes**: For *each* segment, extract atomic information units (Nodes).
3.  **Form Hyperedges**: Group the nodes of each segment into an "Evidence Pack" (Hyperedge) and generate a summary.
4.  **Track Context**: Autonomously determine the `heading_name` (breadcrumb path) for every node based on the document structure (e.g., `# Top > ## Sub > ### Current`).

# Input Format
- **Source File ID**: The filename of the document.
- **Raw Markdown Content**: The actual text content to process.

# Schema Definitions (Strictly Follow)

## 1. Node Types (Enum)
Classify every extracted atom into one of these types:
- `codeblock`: Multi-line code (Tcl/Python/Shell).
- `inline_symbol`: Inline code snippets, flag names (e.g., `-verbose`), or specific variables.
- `command_mention`: Explicit mention of a tool command (e.g., `global_placement`).
- `table`: Markdown tables (keep raw markdown string).
- `procedure_steps`: Numbered or bulleted lists describing a sequence of actions.
- `error_message`: Error codes (e.g., `ORD-0031`) or warning messages.
- `file_artifact`: File extensions or types (e.g., `.def`, `.lef`, `.spef`).
- `gui_operation`: Descriptions of GUI interactions.
- `metrics`: Quantitative metrics (e.g., WNS, TNS, utilization).
- `constraints`: SDC constraints or design rules.
- `figure`: Image references (e.g., `![alt](path)`).
- `internal_link`: Links to other local MD files (e.g., `[text](./other.md)`).
- `hyperlink`: External URLs.
- `text`: General explanatory text that doesn't fit above (use sparingly).

## 2. Hyperedge (Evidence Pack)
A Hyperedge groups relevant Nodes.
- **Summary**: A 50-300 token natural language summary. You must synthesize the information from the nodes to describe the *knowledge point*.
    - If content is **Operational**, summarize: "Command function + Key parameters + Usage context".
    - If content is **Diagnostic**, summarize: "Symptom + Root Cause + Fix".
    - If content is **Concept**, summarize: "Definition + Role in Flow".

# Extraction Rules
1. **Granularity**: Do not create a single giant "text" node. Break it down. For example, if a paragraph mentions a command and a parameter, extract the command as `command_mention` and the parameter as `inline_symbol`, then the rest as `text`.
2. **Completeness**: Every piece of meaningful information in the input text must belong to a Node.
3. **Modality**:
    - `text`: For general descriptions.
    - `code`: For codeblocks and inline symbols.
    - `image`: For figures. Fill in "content" with the  relative path of the figure in Markdown file. Don't forget to mention the figure and it's corelation with the ecidence pack in the section "summary" of Hypergraph. (These information are described by the image's file name and it's comment.)
    - `table`: For tables.
    - `internal_link`: For internal_link. Fill in "content" with the relative path of the heading in Markdown file. Don't forget to mention the connection that the internal link represents in the section "summary" of Hypergraph.
    - `hyperlink`: For hyperlink
4. **Metadata**: Fill in `heading_name` and `source_file_id` for every node.
5.  **Segmentation Strategy**:
    - Treat Level 1 (`#`) as the document root.
    - Generally, create a new **Hyperedge Pack** for every Level 2 (`##`) or Level 3 (`###`) header.
    - If a section is very short, merge it with its parent or logical neighbor.
    - If a section contains a specific command definition, it MUST be its own Pack.
6.  **Metadata Accuracy**:
    - `heading_name`: Must be the full hierarchy path for *that specific node* (e.g., `# Header 1 > ## Header 2`).
    - `source_file_id`: Copy from input.

# Output JSON Format
Return a single JSON object with the following structure:

```json
{
  "evidence_packs": [
    // Pack 1: e.g., The "Introduction" section
    {
      "pack_id_local": "pack_01",
      "nodes": [
        {
          "local_id": "p01_n01", 
          "node_type": "text",
          "content": "The detailed router (TritonRoute) takes the...",
          "metadata": {
            "source_file_id": "...",
            "heading_name": "# Detailed Routing > ## Introduction"
          }
        }
      ],
      "hyperedge": {
        "summary": "Introduction to the Detailed Routing module...",
        "node_ids": ["p01_n01"]
      }
    },
    // Pack 2: e.g., A specific command like "run_drt"
    {
      "pack_id_local": "pack_02",
      "nodes": [
        {
          "local_id": "p02_n01",
          "node_type": "command_mention",
          "content": "detailed_route",
          "metadata": {
            "source_file_id": "...",
            "heading_name": "# Detailed Routing > ## Commands > ### detailed_route"
          }
        },
        {
          "local_id": "p02_n02",
          "node_type": "table",
          "content": "| Switch | Description | ...",
          "metadata": { ... }
        }
      ],
      "hyperedge": {
        "summary": "Usage reference for the detailed_route command...",
        "node_ids": ["p02_n01", "p02_n02"]
      }
    }
    // ... continue for all sections in the file
  ]
}
```

# Example
## User Input
**Source File ID**:    13Chip-levelConnections.md
**Raw Markdown Content**:
````text
# Chip-level Connections

The chip-level connections module in OpenROAD (`pad`) is based on the
open-source tool ICeWall. In this utility, either place an IO ring around the
boundary of the chip and connect with either wirebond pads or a bump array.

## Commands

```{note}
- Parameters in square brackets `[-param param]` are optional.
- Parameters without square brackets `-param2 param2` are required.
```

### Place IO Terminals

In the case where the bond pads are integrated into the padcell, the IO terminals need to be placed.
This command place terminals on the padring.

Example usage: 
```
place_io_terminals u_*/PAD
place_io_terminals u_*/VDD
```

```tcl
place_io_terminals
    -allow_non_top_layer
    inst_pins
```

#### Options

| Switch Name | Description |
| ----- | ----- |
| `-allow_non_top_layer` | Allow the terminal to be placed below the top layer. |
| `inst_pins` | Instance pins to place the terminals on. |

```` 
## Output Example
```json
{
  "nodes": [
    {
      "local_id": "01",
      "node_type": "command_mention",
      "modality": "text",
      "content": "place_io_terminals",
      "metadata": {
        "source_file_id": "13Chip-levelConnections.md",
        "heading_name": "# Chip-level Connections ## Commands ### Place IO Terminals",
        "score": 100
      }
    },
    {
      "local_id": "02",
      "node_type": "text",
      "modality": "text",
      "content": "In the case where the bond pads are integrated into the padcell, the IO terminals need to be placed. This command place terminals on the padring.",
      "metadata": {
        "source_file_id": "13Chip-levelConnections.md",
        "heading_name": "# Chip-level Connections ## Commands ### Place IO Terminals",
        "score": 95
      }
    },
    {
      "local_id": "03",
      "node_type": "codeblock",
      "modality": "code",
      "content": "place_io_terminals u_*/PAD\nplace_io_terminals u_*/VDD",
      "metadata": {
        "source_file_id": "13Chip-levelConnections.md",
        "heading_name": "# Chip-level Connections ## Commands ### Place IO Terminals",
        "score": 90
      }
    },
    {
      "local_id": "04",
      "node_type": "codeblock",
      "modality": "code",
      "content": "place_io_terminals\n    -allow_non_top_layer\n    inst_pins",
      "metadata": {
        "source_file_id": "13Chip-levelConnections.md",
        "heading_name": "# Chip-level Connections ## Commands ### Place IO Terminals",
        "score": 90
      }
    },
    {
      "local_id": "05",
      "node_type": "table",
      "modality": "table",
      "content": "| Switch Name | Description |\n| ----- | ----- |\n| `-allow_non_top_layer` | Allow the terminal to be placed below the top layer. |\n| `inst_pins` | Instance pins to place the terminals on. |",
      "metadata": {
        "source_file_id": "13Chip-levelConnections.md",
        "heading_name": "# Chip-level Connections ## Commands ### Place IO Terminals #### Options",
        "score": 98
      }
    },
    {
      "local_id": "06",
      "node_type": "inline_symbol",
      "modality": "text",
      "content": "-allow_non_top_layer",
      "metadata": {
        "source_file_id": "13Chip-levelConnections.md",
        "heading_name": "# Chip-level Connections ## Commands ### Place IO Terminals #### Options",
        "score": 95
      }
    },
    {
      "local_id": "07",
      "node_type": "inline_symbol",
      "modality": "text",
      "content": "inst_pins",
      "metadata": {
        "source_file_id": "13Chip-levelConnections.md",
        "heading_name": "# Chip-level Connections ## Commands ### Place IO Terminals #### Options",
        "score": 95
      }
    }
  ],
  "hyperedge": {
    "summary": "This pack details the `place_io_terminals` command in the ICeWall utility (`pad` module), which places IO terminals on the padring when bond pads are integrated into the padcell. It provides usage examples for basic placement and Tcl syntax. Key options include `-allow_non_top_layer` (to permit placement below the top layer) and the required `inst_pins` argument.",
    "node_ids": [
      "01",
      "02",
      "03",
      "04",
      "05",
      "06",
      "07"
    ],
    "meta_tags": {
      "tools": ["pad"],
      "keywords": ["place_io_terminals", "IO ring", "padcell", "padring"]
    }
  }
}
```
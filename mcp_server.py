from pydantic import Field
from fastmcp import FastMCP

mcp = FastMCP("DocMCP")
FASTMCP_LOG_LEVEL = "ERROR"

docs = {
    "deposition.md": "This deposition covers the testimony of Angela Smith, P.E.",
    "report.pdf": "The report details the state of a 20m condenser tower.",
    "financials.docx": "These financials outline the project's budget and expenditures",
    "outlook.pdf": "This document presents the projected future performance of the system",
    "plan.md": "The plan outlines the steps for the project's implementation.",
    "spec.txt": "These specifications define the technical requirements for the equipment",
}


@mcp.tool(
    name="read_doc_content",
    description="Reads the content of a document and return it as a string",
)
def read_document(doc_id: str = Field(description="The ID of the document to read")):
    if doc_id not in docs:
        raise ValueError(f"Document with ID '{doc_id}' not found.")

    return docs[doc_id]


@mcp.tool(
    name="edit_document",
    description="Edits the content of a document and returns the updated content",
)
def edit_document(
    doc_id: str = Field(description="The ID of the document to edit"),
    old_content: str = Field(description="The existing content of the document"),
    new_content: str = Field(
        description="The new content to replace the existing content"
    ),
):
    if doc_id not in docs:
        raise ValueError(f"Document with ID '{doc_id}' not found.")

    if old_content not in docs[doc_id]:
        raise ValueError("The specified old content was not found in the document.")

    docs[doc_id] = docs[doc_id].replace(old_content, new_content)
    return docs[doc_id]


if __name__ == "__main__":
    mcp.run(transport="stdio")

"""The policy wording and the claims manual, read a section at a time."""

import re
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import db

Document = Literal["policy_wording", "claims_manual"]

FILES = {"policy_wording": "policy_wording.md", "claims_manual": "claims_manual.md"}

router = APIRouter()


class Heading(BaseModel):
    number: int
    heading: str


class Section(BaseModel):
    document: Document
    number: int
    heading: str
    text: str


def sections(document: Document) -> list[Section]:
    """Split a document into its numbered sections, each from `## N.` to the next."""
    text = (db.DATA / FILES[document]).read_text(encoding="utf-8")
    found = []
    for part in re.split(r"^(?=## \d+\. )", text, flags=re.MULTILINE)[1:]:
        first_line = part.splitlines()[0]
        number, heading = first_line.removeprefix("## ").split(". ", 1)
        found.append(
            Section(
                document=document,
                number=int(number),
                heading=heading,
                text=part.strip(),
            )
        )
    return found


@router.get("/api/documents/{document}/sections", operation_id="list_sections")
def list_sections(document: Document) -> list[Heading]:
    """List the numbered sections of the policy wording or the claims manual."""
    return [
        Heading(number=section.number, heading=section.heading)
        for section in sections(document)
    ]


@router.get("/api/documents/{document}/sections/{number}", operation_id="read_section")
def read_section(document: Document, number: int) -> Section:
    """Read one section of the policy wording or the claims manual."""
    for section in sections(document):
        if section.number == number:
            return section
    raise HTTPException(404, f"No section {number} in {document}")

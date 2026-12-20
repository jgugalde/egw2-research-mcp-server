# Changelog

## 2.0.0 — 2026-12-19

First release of the EPUB edition, a companion to egw-research-mcp-server
1.3.0 (the EGW Research 2008 CD-ROM edition). Index schema `5-epub`.

Index (`build_index.py`):
- Builds `egw2.sqlite` from the White Estate's EPUBs on egwwritings.org: 642
  works in seven libraries (`EGW`, `BIO`, `REF`, `DOC`, `STOR`, `SG`, `HIST`),
  405,765 paragraphs and lines, 389,271 with references.
- Rebuilds printed references from the EPUBs' page breaks (both the XHTML and
  the older HTML styles, and `page-map.xml`): `{AH 21.3}`, roman front pages
  `{ApM iii.2}`, periodicals `{RH, November 21, 1907 par. 3}`, and `{IRI ¶1}`
  for works without pages.
- Rules for which lines get a paragraph number, measured against the CD-ROM
  index and checked on egwwritings.org: letter headings, signatures, centred
  editorial lines, poem sources and devotional passage lines are kept but
  unnumbered; text continued after a page break, quoted poem lines and lone
  source lines are joined to the paragraph before.
- Keeps each compilation paragraph's printed source (15,764 paragraphs).
- 51,633 Bible citations; Webster's 1828 Dictionary, A to E (22,927 entries).
- `works.json`: an editable catalogue of every EPUB's library, collection,
  year and author, with `skip` for files to leave out.

New tools and changes from egw-research:
- Tools renamed `egw2_*` so both servers can run together.
- `egw2_from_source`: find the compilation paragraphs drawn from an original
  (exact citation first, then all the words).
- Every result shows its source line where the book prints one, and
  unnumbered lines with their page.
- Study guides library `SG`; asking for the Pioneers library (`APL`) explains
  where to find it.
- `egw_topic` and `egw_bibliography` are not included (no such data in the
  EPUBs).

PDF rebuild (`pdf2epub.py`):
- Rebuilds an EPUB from a White Estate PDF when the EPUB is empty; used for
  PH045, PH083, PH088, PH141 and PH153 (138 of 139 references match the
  CD-ROM).

Tests:
- `tests/check_index.py`, `tests/test_tools.py` (122 checks),
  `tests/test_quick.py`, `tests/test_performance.py` and
  `tests/compare_with_cdrom.py` (94.9% of the CD-ROM's references match).

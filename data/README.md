# data/

Put the White Estate's EPUB books here, named as egwwritings.org names them:
`en_` + the book's code + `.epub`, for example `en_AH.epub` (*The Adventist
Home*) or `en_RH.epub` (*The Review and Herald*). The Adventist Pioneer EPUBs
you make with `apl2epub.py` go here too, as `apl_` + code + `.epub`
(`apl_ARSH.epub`, `apl_LOM.epub` …).

Everything in this folder except this README is git-ignored. The books are
© Ellen G. White Estate, Inc. and their publishers, licensed for your personal
use only, and must not be committed.

## Which files

`works.json` in the project folder lists every file the index expects (1,054
entries: 655 White Estate EPUBs and 399 Pioneer works), with its code, title,
library and collection. A file that is not
listed there is not indexed; add an entry for it to include it.

## Downloading

1. Find the book in the White Estate's full collection at
   [egwwritings.org/allCollection/en](https://egwwritings.org/allCollection/en),
   or open it on [egwwritings.org](https://egwwritings.org).
2. Choose the **EPUB** download. Keep the file name it is given
   (`en_CODE.epub`).
3. Save it in this folder.

A duplicate download named like `en_CODE (1).epub` can be deleted.

Two books sit outside the EGW Writings collection or under another name:

- **Ellen G. White Comments, SDA Bible Commentary** (`en_1BC.epub` … `en_7BC.epub`,
  `en_7ABC.epub`) are in the **Bible › Commentaries** collection.
- **Christian Service** is listed as `1ChS`, but its download link fails; the file
  is served under its old name, `en_ChS.epub`
  ([direct link](https://media2.egwwritings.org/epub/en_ChS.epub)).

## The Adventist Pioneers

Almost none of the Words of the Adventist Pioneers are on egwwritings.org as
EPUBs (2 of its 676 Pioneer titles). `apl2epub.py` writes them from the index of
[egw-research-mcp-server](https://github.com/jgugalde/egw-research-mcp-server),
which you build from your own EGW Research 2008 CD-ROM:

```
python apl2epub.py ../egw-research-mcp-server/egw.sqlite
```

It writes 399 files (about 100 MB) in about 15 seconds. Each paragraph carries
the CD-ROM's own reference, date, author and headings, so the index cites the
Pioneers exactly as the CD-ROM does (`{1846 ORLC, LOM 36.1}`). The files open
in any EPUB reader too. They are © the Adventist Pioneer Library in form and
format and, like the CD-ROM, for your personal use.

## Empty EPUBs

A few EPUBs on egwwritings.org contain only a cover and a table of contents.
`build_index.py` skips them and says so. Download the book's **PDF** instead,
put it here as `en_CODE.pdf`, and rebuild the EPUB from it:

```
python pdf2epub.py --reference ../egw-research-mcp-server/egw.sqlite data/en_CODE.pdf
```

This needs `pdftotext` from [Poppler](https://poppler.freedesktop.org/) on the
PATH. `--reference` is optional: it lets the CD-ROM index settle page turns
the PDF leaves unclear. Then clear the file's `skip` in `works.json` and
rebuild the index.

The five pamphlets rebuilt this way are PH045, PH083, PH088, PH141 and PH153.
`IC` and `LTJML` are empty and have no PDF.

## Webster's 1828, A to Z

The White Estate's EPUB of Webster's 1828 (`en_NWAD.epub`) ends at
EXISTENCE. The CD-ROM has the whole dictionary, and the egw-research index
holds it. Copy it here with

```
python webster_from_cdrom.py ../egw-research-mcp-server/egw.sqlite
```

It writes `webster1828.jsonl.gz` (70,568 entries, about 5 MB) in a few
seconds. `build_index.py` then loads it in place of the EPUB, and
`egw2_define` covers A to Z.

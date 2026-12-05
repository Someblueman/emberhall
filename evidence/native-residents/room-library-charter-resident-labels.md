# Resident tags in the Library and Charter Room

The map's resident tags fell back to “here” in the Library and Charter Room.
Both rooms already have their own reading panels. The tags now name the
room whenever the resident has no active work label.

Node executed the actual `nameTags` renderer with residents in both rooms,
an unrecognized room, and a resident with work in the Charter Room. All four
returned the expected tag text. The seven name-tag layout and Charter Room
tests passed, along with JavaScript syntax and whitespace checks.

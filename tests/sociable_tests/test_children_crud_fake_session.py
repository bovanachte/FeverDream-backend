# tests/sociable_tests/test_children_crud_fake_session.py

import pytest
from dataclasses import dataclass, field
from datetime import date
from typing import Optional, List


# ----- simpele domeinachtige testklassen (zonder ORM/Pydantic) -----


@dataclass
class TestParentProfile:
    id: int
    email: str


@dataclass
class TestChild:
    id: Optional[int] = None
    name: str = ""
    date_of_birth: Optional[date] = None
    medical_history: Optional[str] = None
    code: Optional[str] = None
    parents: List[TestParentProfile] = field(default_factory=list)


class InMemoryChildrenContext:
    """
    In‑process 'mini database' die dezelfde logica ondersteunt
    als je echte children‑CRUD (codegeneratie, parent‑linking, filtering, update).
    Geen externe DB, wel sociable: Child + Parent samenwerken echt.
    """

    def __init__(self) -> None:
        self.children: dict[int, TestChild] = {}
        self.parents: dict[int, TestParentProfile] = {}
        self._next_child_id = 1
        self._next_parent_id = 1

    # ---------- parent helpers ----------

    def add_parent(self, email: str) -> TestParentProfile:
        p = TestParentProfile(id=self._next_parent_id, email=email)
        self.parents[p.id] = p
        self._next_parent_id += 1
        return p

    # ---------- child CRUD‑achtige operaties ----------

    def create_child(
        self,
        name: str,
        dob: date,
        history: Optional[str],
        parent_ids: Optional[list[int]],
    ) -> TestChild:
        child = TestChild(
            id=self._next_child_id,
            name=name,
            date_of_birth=dob,
            medical_history=history,
        )
        self._next_child_id += 1

        # zelfde code‑logica als in je echte create_child_db
        prefix = name.strip()[:3].upper()
        child.code = f"CHILD-{child.id}-{prefix}"
        self.children[child.id] = child

        if parent_ids:
            for pid in parent_ids:
                parent = self.parents.get(pid)
                if parent and parent not in child.parents:
                    child.parents.append(parent)

        return child

    def get_child(self, child_id: int) -> Optional[TestChild]:
        return self.children.get(child_id)

    def get_child_by_code(self, code: str) -> Optional[TestChild]:
        for c in self.children.values():
            if c.code == code:
                return c
        return None

    def get_children_for_parent(self, parent_id: int) -> list[TestChild]:
        return [
            c for c in self.children.values()
            if any(p.id == parent_id for p in c.parents)
        ]

    def update_child(
        self,
        child_id: int,
        *,
        name: Optional[str] = None,
        history: Optional[str] = None,
    ) -> Optional[TestChild]:
        child = self.children.get(child_id)
        if not child:
            return None
        if name is not None:
            child.name = name
        if history is not None:
            child.medical_history = history
        return child

    def link_child_to_parent(self, code: str, parent_id: int) -> Optional[TestChild]:
        child = self.get_child_by_code(code)
        if not child:
            return None
        parent = self.parents.get(parent_id)
        if not parent:
            return None
        if parent not in child.parents:
            child.parents.append(parent)
        return child


# ---------- sociable tests op de in‑memory context ----------


@pytest.mark.sociable
def test_create_child_generates_code_and_no_parents():
    ctx = InMemoryChildrenContext()

    child = ctx.create_child(
        name="Alice",
        dob=date(2020, 1, 1),
        history="None",
        parent_ids=None,
    )

    assert child.id == 1
    assert child.name == "Alice"
    assert child.date_of_birth == date(2020, 1, 1)
    assert child.medical_history == "None"
    assert child.code == "CHILD-1-ALI"
    assert child.parents == []


@pytest.mark.sociable
def test_create_child_links_parents_when_ids_provided():
    ctx = InMemoryChildrenContext()
    p1 = ctx.add_parent("p1@example.com")
    p2 = ctx.add_parent("p2@example.com")

    child = ctx.create_child(
        name="Bob",
        dob=date(2019, 5, 5),
        history="Asthma",
        parent_ids=[p1.id, p2.id],
    )

    parent_ids = {p.id for p in child.parents}
    assert parent_ids == {p1.id, p2.id}


@pytest.mark.sociable
def test_get_child_and_get_child_by_code():
    ctx = InMemoryChildrenContext()
    c = ctx.create_child("Charlie", date(2018, 3, 3), None, None)

    assert ctx.get_child(c.id) is c
    assert ctx.get_child(999999) is None

    assert ctx.get_child_by_code(c.code) is c
    assert ctx.get_child_by_code("UNKNOWN") is None


@pytest.mark.sociable
def test_get_children_for_parent_filters_correctly():
    ctx = InMemoryChildrenContext()
    p = ctx.add_parent("parent@example.com")

    c1 = ctx.create_child("Eva", date(2020, 1, 1), None, [p.id])
    c2 = ctx.create_child("Finn", date(2019, 2, 2), None, [p.id])
    ctx.create_child("Ghost", date(2019, 3, 3), None, None)

    children = ctx.get_children_for_parent(p.id)
    ids = {c.id for c in children}
    assert ids == {c1.id, c2.id}


@pytest.mark.sociable
def test_update_child_updates_only_given_fields():
    ctx = InMemoryChildrenContext()
    c = ctx.create_child("Gina", date(2016, 4, 4), "Old", None)

    updated = ctx.update_child(c.id, name="Gina Updated", history="New history")

    assert updated is not None
    assert updated.name == "Gina Updated"
    assert updated.medical_history == "New history"
    assert updated.date_of_birth == date(2016, 4, 4)


@pytest.mark.sociable
def test_update_child_returns_none_when_not_found():
    ctx = InMemoryChildrenContext()

    result = ctx.update_child(999999, name="Nobody")
    assert result is None


@pytest.mark.sociable
def test_link_child_to_parent_links_when_both_exist():
    ctx = InMemoryChildrenContext()
    p = ctx.add_parent("p@example.com")
    c = ctx.create_child("Henry", date(2015, 5, 5), None, None)

    linked = ctx.link_child_to_parent(c.code, p.id)

    assert linked is not None
    assert p.id in {pp.id for pp in linked.parents}


@pytest.mark.sociable
def test_link_child_to_parent_returns_none_when_child_not_found():
    ctx = InMemoryChildrenContext()
    p = ctx.add_parent("p@example.com")

    result = ctx.link_child_to_parent("UNKNOWN", p.id)
    assert result is None


@pytest.mark.sociable
def test_link_child_to_parent_returns_none_when_parent_not_found():
    ctx = InMemoryChildrenContext()
    c = ctx.create_child("Ivy", date(2014, 6, 6), None, None)

    result = ctx.link_child_to_parent(c.code, 999999)
    assert result is None


@pytest.mark.sociable
def test_link_child_to_parent_does_not_duplicate_parent():
    ctx = InMemoryChildrenContext()
    p = ctx.add_parent("dup@example.com")
    c = ctx.create_child("Jack", date(2013, 7, 7), None, None)

    ctx.link_child_to_parent(c.code, p.id)
    ctx.link_child_to_parent(c.code, p.id)

    assert len(c.parents) == 1

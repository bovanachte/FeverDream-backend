# tests/sociable_tests/test_children_models_orm.py

import pytest
from datetime import date

from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    Table,
    Date,
    create_engine,
    select,
)
from sqlalchemy.orm import relationship, declarative_base, Session, selectinload

TestBase = declarative_base()

class TestParentProfile(TestBase):
    __tablename__ = "parents_profiles"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)

    children = relationship(
        "TestChild",
        secondary="child_parent_links",
        back_populates="parents",
    )


child_parent_association = Table(
    "child_parent_links",
    TestBase.metadata,
    Column(
        "child_id",
        Integer,
        ForeignKey("children.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "parent_id",
        Integer,
        ForeignKey("parents_profiles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class TestChild(TestBase):
    __tablename__ = "children"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    date_of_birth = Column(Date, nullable=False)
    medical_history = Column(String, nullable=True)
    code = Column(String, unique=True, index=True)

    parents = relationship(
        "TestParentProfile",
        secondary=child_parent_association,
        back_populates="children",
    )

@pytest.fixture(scope="module")
def engine():
    engine = create_engine("sqlite:///:memory:", echo=False, future=True)
    TestBase.metadata.create_all(engine)
    return engine


@pytest.fixture
def db(engine):
    with Session(engine, future=True) as session:
        yield session
        session.rollback()

def _create_parent(db: Session, email: str) -> TestParentProfile:
    parent = TestParentProfile(email=email)
    db.add(parent)
    db.commit()
    db.refresh(parent)
    return parent


def _create_child(
    db: Session,
    name: str,
    dob: date,
    history: str | None = None,
    code: str | None = None,
) -> TestChild:
    child = TestChild(
        name=name,
        date_of_birth=dob,
        medical_history=history,
        code=code,
    )
    db.add(child)
    db.commit()
    db.refresh(child)
    return child


@pytest.mark.sociable
def test_child_can_have_multiple_parents(db: Session):
    parent1 = _create_parent(db, "p1@example.com")
    parent2 = _create_parent(db, "p2@example.com")
    child = _create_child(db, "Alice", date(2020, 1, 1), "None", code="CHILD-1-ALI")

    child.parents.append(parent1)
    child.parents.append(parent2)
    db.commit()
    db.refresh(child)

    assert {p.id for p in child.parents} == {parent1.id, parent2.id}

    db.refresh(parent1)
    db.refresh(parent2)
    assert child.id in {c.id for c in parent1.children}
    assert child.id in {c.id for c in parent2.children}


@pytest.mark.sociable
def test_parent_can_have_multiple_children(db: Session):
    parent = _create_parent(db, "parent@example.com")
    child1 = _create_child(db, "Bob", date(2019, 5, 5), None, code="CHILD-2-BOB")
    child2 = _create_child(db, "Charlie", date(2018, 3, 3), None, code="CHILD-3-CHA")

    parent.children.append(child1)
    parent.children.append(child2)
    db.commit()
    db.refresh(parent)

    ids = {c.id for c in parent.children}
    assert ids == {child1.id, child2.id}

    db.refresh(child1)
    db.refresh(child2)
    assert parent.id in {p.id for p in child1.parents}
    assert parent.id in {p.id for p in child2.parents}

@pytest.mark.sociable
def test_child_parent_association_has_single_link(db: Session):
    parent = _create_parent(db, "dup@example.com")
    child = _create_child(db, "Daisy", date(2017, 7, 7), None, code="CHILD-4-DAI")

    # in echte code append je normaal maar één keer (of check je eerst)
    child.parents.append(parent)
    db.commit()
    db.refresh(child)

    assert len(child.parents) == 1
    assert child.parents[0].id == parent.id

@pytest.mark.sociable
def test_deleting_child_cascades_association_links(db: Session):
    parent = _create_parent(db, "cascade@example.com")
    child = _create_child(db, "Eva", date(2016, 4, 4), None, code="CHILD-5-EVA")

    child.parents.append(parent)
    db.commit()
    db.refresh(child)

    db.delete(child)
    db.commit()

    db.refresh(parent)
    assert parent.children == []


@pytest.mark.sociable
def test_query_children_with_parents_eager_loaded(db: Session):
    parent = _create_parent(db, "eager@example.com")
    child = _create_child(db, "Finn", date(2015, 2, 2), None, code="CHILD-6-FIN")

    child.parents.append(parent)
    db.commit()

    result = db.execute(
        select(TestChild)
        .options(selectinload(TestChild.parents))
        .where(TestChild.id == child.id)
    )
    fetched = result.scalar_one_or_none()

    assert fetched is not None
    assert len(fetched.parents) == 1
    assert fetched.parents[0].email == "eager@example.com"

@pytest.mark.sociable
def test_child_parent_association_raises_on_duplicate_link(db: Session):
    parent = _create_parent(db, "dup2@example.com")
    child = _create_child(db, "Dora", date(2017, 8, 8), None, code="CHILD-7-DOR")

    child.parents.append(parent)
    db.commit()
    db.refresh(child)

    with pytest.raises(Exception):
        child.parents.append(parent)
        db.commit()

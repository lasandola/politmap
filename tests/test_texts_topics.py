from pipeline.texts.topics import load_topic_fields

# Die 28 amtlichen Sachbereiche (Stammdaten-Kategorie 123), Stand 6.12.2026.
OFFICIAL = {f"12310{n:02d}" for n in range(28)}


def test_every_official_topic_in_exactly_one_field():
    fields = load_topic_fields()
    assert set(fields.official_to_field) == OFFICIAL
    assert len(fields.labels) == 12


def test_labels_in_all_languages():
    fields = load_topic_fields()
    for field, labels in fields.labels.items():
        assert set(labels) == {"de", "fr", "it"}, field
        assert all(v.strip() for v in labels.values()), field
    assert all(f == f.lower() and " " not in f for f in fields.labels)  # stehen in URLs


def test_fields_for_business():
    fields = load_topic_fields()
    # Tierseuchengesetz: Landwirtschaft, Umwelt, Wirtschaft
    assert fields.fields_for(["1231010", "1231023", "1231025"]) == ["economy", "environment"]
    assert fields.fields_for([]) == []
    assert fields.unknown(["1231010", "9999999"]) == ["9999999"]

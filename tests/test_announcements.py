"""Announcement labels stay factual. priced_in is not inferred from a subject line."""

from setu.data.announcements import label_announcement


def test_an_announcement_subject_is_labelled_without_calling_it_priced_in():
    record = label_announcement(
        {
            "symbol": "RELIANCE",
            "desc": "Board Meeting",
            "sort_date": "2016-01-04 16:01:00",
            "sm_isin": "INE002A01018",
            "seq_id": "1",
            "attchmntFile": "https://nsearchives.nseindia.com/corporate/example.pdf",
        }
    )
    assert record["data_label"] == "FACT"
    assert record["priced_in"] == "unknown"
    assert record["when_first_public"] == "2016-01-04 16:01:00"
    assert record["is_new"] is None
    assert "RELIANCE" in record["what"]

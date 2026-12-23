import readmodel

def test_projection_deduplicates_and_ignores_older_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(readmodel, "DB", str(tmp_path / "read.db"))
    base={"eventId":"e2", "eventType":"ShipmentStatusChanged", "source":"shipping", "orderId":"o1", "sequence":2, "data":{"shipmentId":"s1", "status":"SHIPPED", "city":"Rabat", "trackingNumber":"T1"}}
    assert readmodel.apply(base)
    assert not readmodel.apply(base)
    older={**base,"eventId":"e1","sequence":1,"data":{**base["data"],"status":"PREPARING"}}
    assert readmodel.apply(older)
    result=readmodel.dashboard()
    assert result["total"]==1 and result["byStatus"]=={"SHIPPED":1}

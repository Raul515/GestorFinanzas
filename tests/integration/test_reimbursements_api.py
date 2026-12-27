def test_reimbursements_rest_api_flow_and_http_400_guards(client, seed_data):
    """Verifica el contrato REST /transactions/ para gastos compartidos, reembolsos Bizum y guardias HTTP 400."""
    # 1. Ingreso base de 2.000 €
    r_inc = client.post(
        "/transactions/",
        json={
            "date": "2026-12-01",
            "subcategory_id": seed_data["sub_salario_id"],
            "amount": 2000.0,
            "description": "Nómina Diciembre",
        },
    )
    assert r_inc.status_code == 200

    # 2. Gasto compartido de 90 €
    r_exp = client.post(
        "/transactions/",
        json={
            "date": "2026-12-12",
            "subcategory_id": seed_data["sub_ocio_id"],
            "amount": 90.0,
            "description": "Cena grupo",
            "is_reimbursable": True,
        },
    )
    assert r_exp.status_code == 200
    exp_data = r_exp.json()
    assert exp_data["is_reimbursable"] is True
    assert exp_data["reimbursed_amount"] == 0.0
    assert exp_data["net_amount"] == 90.0

    # 3. Reembolso válido de 60 €
    r_bizum = client.post(
        "/transactions/",
        json={
            "date": "2026-12-12",
            "subcategory_id": seed_data["sub_salario_id"],
            "amount": 60.0,
            "description": "Bizums amigos",
            "reimburses_transaction_id": exp_data["id"],
        },
    )
    assert r_bizum.status_code == 200
    bizum_data = r_bizum.json()
    assert bizum_data["reimburses_transaction_id"] == exp_data["id"]

    # 4. Intentar reembolsar 40 € adicionales (> 30 € restantes) debe devolver HTTP 400
    r_excess = client.post(
        "/transactions/",
        json={
            "date": "2026-12-13",
            "subcategory_id": seed_data["sub_salario_id"],
            "amount": 40.0,
            "description": "Bizum excedido",
            "reimburses_transaction_id": exp_data["id"],
        },
    )
    assert r_excess.status_code == 400
    assert "supera el importe pendiente" in r_excess.json()["detail"]

    # 5. Intentar reembolsar sobre un ingreso debe devolver HTTP 400
    r_on_inc = client.post(
        "/transactions/",
        json={
            "date": "2026-12-13",
            "subcategory_id": seed_data["sub_salario_id"],
            "amount": 10.0,
            "description": "Bizum sobre nómina",
            "reimburses_transaction_id": r_inc.json()["id"],
        },
    )
    assert r_on_inc.status_code == 400

    # 6. Listado mensual refleja net_amount = 30.0 y reimbursed_amount = 60.0
    r_list = client.get("/transactions/?month=2026-12")
    assert r_list.status_code == 200
    items = r_list.json()
    updated_exp = next(i for i in items if i["id"] == exp_data["id"])
    assert updated_exp["reimbursed_amount"] == 60.0
    assert updated_exp["net_amount"] == 30.0

    # 6b. Bloqueo estricto HTTP 400 al intentar borrar gasto original con reembolsos vinculados (Fase 4)
    r_del_blocked = client.delete(f"/transactions/{exp_data['id']}")
    assert r_del_blocked.status_code == 400
    assert "Elimina primero los reembolsos asociados" in r_del_blocked.json()["detail"]

    # 6c. Bloqueo HTTP 400 al intentar desmarcar is_reimbursable si ya tiene reembolsos
    r_unmark_blocked = client.patch(
        f"/transactions/{exp_data['id']}/reimbursable",
        json={"is_reimbursable": False},
    )
    assert r_unmark_blocked.status_code == 400

    # 7. Borrar el reembolso restaura net_amount = 90.0 y habilita desmarcar / borrar el gasto original
    r_del = client.delete(f"/transactions/{bizum_data['id']}")
    assert r_del.status_code == 200
    items_after = client.get("/transactions/?month=2026-12").json()
    restored_exp = next(i for i in items_after if i["id"] == exp_data["id"])
    assert restored_exp["reimbursed_amount"] == 0.0
    assert restored_exp["net_amount"] == 90.0

    # 8. Gasto NO compartido: bloquea reembolso (HTTP 400), pero PATCH /reimbursable lo habilita
    r_plain = client.post(
        "/transactions/",
        json={
            "date": "2026-12-14",
            "subcategory_id": seed_data["sub_ocio_id"],
            "amount": 40.0,
            "description": "Entradas sin marcar",
            "is_reimbursable": False,
        },
    )
    assert r_plain.status_code == 200
    plain_id = r_plain.json()["id"]

    r_reimb_plain_fail = client.post(
        "/transactions/",
        json={
            "date": "2026-12-14",
            "subcategory_id": seed_data["sub_salario_id"],
            "amount": 20.0,
            "description": "Bizum no permitido aún",
            "reimburses_transaction_id": plain_id,
        },
    )
    assert r_reimb_plain_fail.status_code == 400

    r_patch_on = client.patch(
        f"/transactions/{plain_id}/reimbursable",
        json={"is_reimbursable": True},
    )
    assert r_patch_on.status_code == 200
    assert r_patch_on.json()["is_reimbursable"] is True

    r_reimb_plain_ok = client.post(
        "/transactions/",
        json={
            "date": "2026-12-14",
            "subcategory_id": seed_data["sub_salario_id"],
            "amount": 20.0,
            "description": "Bizum tras marcar compartido",
            "reimburses_transaction_id": plain_id,
        },
    )
    assert r_reimb_plain_ok.status_code == 200


def test_mobile_sync_reimbursement_api_and_excess_http_400(client, seed_data):
    """Verifica /api/mobile/sync y /api/mobile/summary con reembolsos vinculados y rechazo HTTP 400 ante exceso."""
    r_token = client.get("/api/mobile/admin/pairing-token")
    assert r_token.status_code == 200
    headers = {"X-Mobile-Pairing-Token": r_token.json()["pairing_token"]}

    # Sincronizar gasto + reembolso offline en el mismo lote
    sync_ok = client.post(
        "/api/mobile/sync",
        headers=headers,
        json={
            "device_id": "test-phone",
            "transactions": [
                {
                    "event_id": "evt-exp-100",
                    "type": "EXPENSE",
                    "amount": 90.0,
                    "description": "Barbacoa",
                    "date": "2026-12-18",
                    "subcategory_id": seed_data["sub_ocio_id"],
                    "subcategory_name": "Ocio y Salidas",
                    "is_reimbursable": True,
                },
                {
                    "event_id": "evt-reimb-100",
                    "type": "INCOME",
                    "amount": 60.0,
                    "description": "Bizums barbacoa",
                    "date": "2026-12-18",
                    "subcategory_id": seed_data["sub_salario_id"],
                    "subcategory_name": "Nómina",
                    "reimburses_mobile_event_id": "evt-exp-100",
                },
            ],
        },
    )
    assert sync_ok.status_code == 200
    assert sync_ok.json()["processed_count"] == 2

    summary = client.get("/api/mobile/summary?month=2026-12", headers=headers)
    assert summary.status_code == 200
    s_json = summary.json()
    assert s_json["total_income"] == 0.0
    assert s_json["wants"]["spent"] == 30.0
    assert s_json["total_spent"] == 30.0

    # Intentar enviar un segundo reembolso móvil que excede los 30 € restantes -> HTTP 400
    sync_excess = client.post(
        "/api/mobile/sync",
        headers=headers,
        json={
            "device_id": "test-phone",
            "transactions": [
                {
                    "event_id": "evt-reimb-excess",
                    "type": "INCOME",
                    "amount": 35.0,
                    "description": "Bizum extra inválido",
                    "date": "2026-12-19",
                    "subcategory_id": seed_data["sub_salario_id"],
                    "subcategory_name": "Nómina",
                    "reimburses_mobile_event_id": "evt-exp-100",
                }
            ],
        },
    )
    assert sync_excess.status_code == 400

    # Bloqueo HTTP 400 al intentar borrar desde móvil un gasto con reembolsos vinculados
    del_exp_blocked = client.delete("/api/mobile/transactions/evt-exp-100", headers=headers)
    assert del_exp_blocked.status_code == 400

    # Toggle PATCH /api/mobile/transactions/{identifier}/reimbursable y filtrado [Pauta% en catálogo
    r_pauta = client.post(
        "/transactions/",
        json={
            "date": "2026-12-20",
            "subcategory_id": seed_data["sub_ocio_id"],
            "amount": 15.0,
            "description": "[Pauta] Barrido automático",
        },
    )
    assert r_pauta.status_code == 200
    cat_res = client.get("/api/mobile/catalog", headers=headers)
    assert cat_res.status_code == 200
    concepts = cat_res.json()["frequent_concepts"]
    assert not any(c.startswith("[Pauta") for c in concepts)

    # Sincronizar un gasto no compartido y activarlo con PATCH móvil
    sync_plain = client.post(
        "/api/mobile/sync",
        headers=headers,
        json={
            "device_id": "test-phone",
            "transactions": [
                {
                    "event_id": "evt-exp-plain-200",
                    "type": "EXPENSE",
                    "amount": 25.0,
                    "description": "Pizzas grupo",
                    "date": "2026-12-21",
                    "subcategory_id": seed_data["sub_ocio_id"],
                    "subcategory_name": "Ocio y Salidas",
                    "is_reimbursable": False,
                }
            ],
        },
    )
    assert sync_plain.status_code == 200
    patch_mob = client.patch(
        "/api/mobile/transactions/evt-exp-plain-200/reimbursable",
        headers=headers,
        json={"is_reimbursable": True},
    )
    assert patch_mob.status_code == 200
    assert patch_mob.json()["is_reimbursable"] is True

import base64
import datetime
import os
from pathlib import Path


def test_transactions_put_and_tags_rest_api(client, seed_data):
    """Verifica creación con etiquetas, PUT /transactions/{id}, guardias HTTP 400 y HTTP 404."""
    r_create = client.post(
        "/transactions/",
        json={
            "date": "2026-12-10",
            "subcategory_id": seed_data["sub_ocio_id"],
            "amount": 90.0,
            "description": "Hotel Centro #Viaje-Roma",
            "is_reimbursable": True,
            "tags": ["#Escapada"],
        },
    )
    assert r_create.status_code == 200
    tx = r_create.json()
    assert tx["description"] == "Hotel Centro"
    assert tx["tags"] == ["#escapada", "#viaje-roma"]

    # Vincular reembolso de 60 €
    r_reimb = client.post(
        "/transactions/",
        json={
            "date": "2026-12-11",
            "subcategory_id": seed_data["sub_salario_id"],
            "amount": 60.0,
            "description": "Bizum hotel",
            "reimburses_transaction_id": tx["id"],
        },
    )
    assert r_reimb.status_code == 200
    reimb = r_reimb.json()

    # PUT válido sobre gasto: actualizar concepto, importe >= 60 y etiquetas
    r_put_ok = client.put(
        f"/transactions/{tx['id']}",
        json={
            "date": "2026-12-12",
            "amount": 96.0,
            "description": "Hotel Centro Roma",
            "tags": ["#viaje-roma", "#hotel"],
        },
    )
    assert r_put_ok.status_code == 200
    updated = r_put_ok.json()
    assert updated["date"] == "2026-12-12"
    assert updated["amount"] == 96.0
    assert updated["net_amount"] == 36.0
    assert updated["tags"] == ["#viaje-roma", "#hotel"]

    # PUT inválido: intentar bajar importe por debajo de 60 € reembolsados -> HTTP 400
    r_put_bad = client.put(
        f"/transactions/{tx['id']}",
        json={"amount": 40.0},
    )
    assert r_put_bad.status_code == 400
    assert "reembolsos" in r_put_bad.json()["detail"].lower()

    # PUT inválido sobre reembolso: superar el importe del gasto (96 €) -> HTTP 400
    r_reimb_bad = client.put(
        f"/transactions/{reimb['id']}",
        json={"amount": 120.0},
    )
    assert r_reimb_bad.status_code == 400

    # PUT sobre ID inexistente -> HTTP 404
    r_not_found = client.put(
        "/transactions/999999",
        json={"amount": 10.0},
    )
    assert r_not_found.status_code == 404


def test_mobile_put_transaction_tags_catalog_search_and_receipt(client, seed_data):
    """Verifica PUT /api/mobile/transactions/{identifier}, seguridad por token, tickets, catálogo y búsqueda #tag."""
    # `isolate_sync_folder_for_all_tests` en conftest.py ya aísla BASE_SYNC_DIR en un directorio temporal
    receipts_dir = Path(os.environ["BASE_SYNC_DIR"]) / "mobile" / "receipts"

    r_token = client.get("/api/mobile/admin/pairing-token")
    assert r_token.status_code == 200
    headers = {"X-Mobile-Pairing-Token": r_token.json()["pairing_token"]}

    today_str = datetime.date.today().isoformat()

    # 1. Sincronizar gasto móvil con hashtag inline y etiqueta explícita
    sync_res = client.post(
        "/api/mobile/sync",
        headers=headers,
        json={
            "device_id": "phone-test-021",
            "transactions": [
                {
                    "event_id": "evt-edit-021-1",
                    "type": "EXPENSE",
                    "amount": 28.5,
                    "description": "Pizzas Trastevere #Viaje-Roma",
                    "date": today_str,
                    "subcategory_id": seed_data["sub_ocio_id"],
                    "subcategory_name": "Ocio y Salidas",
                    "tags": ["#cena"],
                }
            ],
        },
    )
    assert sync_res.status_code == 200
    assert sync_res.json()["processed_count"] == 1

    # 2. Rechazo HTTP 403 sin token
    unauth = client.put(
        "/api/mobile/transactions/evt-edit-021-1",
        json={"amount": 30.0},
    )
    assert unauth.status_code == 403

    # 3. Editar por mobile_event_id adjuntando ticket y cambiando importe/etiquetas
    fake_png_b64 = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0test-receipt").decode("ascii")
    put_res = client.put(
        "/api/mobile/transactions/evt-edit-021-1",
        headers=headers,
        json={
            "amount": 32.0,
            "description": "Pizzas Trastevere Centro",
            "tags": ["#viaje-roma", "#restaurantes"],
            "receipt_base64": fake_png_b64,
        },
    )
    assert put_res.status_code == 200
    body = put_res.json()
    assert body["amount"] == 32.0
    assert body["description"] == "Pizzas Trastevere Centro"
    assert body["tags"] == ["#viaje-roma", "#restaurantes"]
    assert body["receipt_filename"] is not None
    saved_receipt = receipts_dir / body["receipt_filename"]
    assert saved_receipt.exists()

    # 4. Editar por ID numérico eliminando el ticket (remove_receipt=True)
    put_remove_receipt = client.put(
        f"/api/mobile/transactions/{body['id']}",
        headers=headers,
        json={"remove_receipt": True},
    )
    assert put_remove_receipt.status_code == 200
    assert put_remove_receipt.json()["receipt_filename"] is None
    assert not saved_receipt.exists()

    # 5. Verificar frequent_tags en /api/mobile/catalog y búsqueda por #viaje-roma
    cat_res = client.get("/api/mobile/catalog", headers=headers)
    assert cat_res.status_code == 200
    assert "#viaje-roma" in cat_res.json()["frequent_tags"]
    assert "#restaurantes" in cat_res.json()["frequent_tags"]

    search_res = client.get(
        "/api/mobile/transactions/search",
        params={"q": "#viaje-roma"},
        headers=headers,
    )
    assert search_res.status_code == 200
    search_payload = search_res.json()
    assert search_payload["total_found"] == 1
    matches = search_payload["items"]
    assert len(matches) == 1
    assert matches[0]["id"] == body["id"]
    assert "#viaje-roma" in matches[0]["tags"]

    # 6. PUT inexistente -> HTTP 404
    missing_res = client.put(
        "/api/mobile/transactions/evt-inexistente",
        headers=headers,
        json={"amount": 10.0},
    )
    assert missing_res.status_code == 404

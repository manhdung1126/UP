from uuid import uuid4

from app.models import DemoMembership


def register(client, email):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "demo-membership-test-123", "displayName": "Demo"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def login(client, email):
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "demo-membership-test-123"}
    )
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["accessToken"]}


def test_admin_can_assign_and_remove_premium_without_changing_other_accounts(client, db):
    admin_email = str(uuid4()) + "@example.test"
    member_email = str(uuid4()) + "@example.test"
    other_email = str(uuid4()) + "@example.test"
    admin_id = register(client, admin_email)
    member_id = register(client, member_email)
    register(client, other_email)
    client.app.state.demo_admin_emails = {admin_email}
    admin = login(client, admin_email)
    member = login(client, member_email)
    other = login(client, other_email)

    assert client.get("/api/v1/demo/membership", headers=member).json() == {
        "userId": member_id, "isPremium": False, "isAdmin": False
    }
    for enabled in (True, True, False):
        changed = client.put(
            f"/api/v1/demo/accounts/{member_id}/premium",
            headers=admin, json={"isPremium": enabled},
        )
        assert changed.status_code == 200, changed.text
        # Check a new login too; the grant belongs to the account, not the tab/token.
        member = login(client, member_email)
        assert client.get("/api/v1/demo/membership", headers=member).json()["isPremium"] is enabled
        assert client.get("/api/v1/demo/membership", headers=other).json()["isPremium"] is False
    listed = client.get("/api/v1/demo/accounts", headers=admin, params={"q": member_email})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == member_id
    assert listed.json()["items"][0]["isPremium"] is False
    assert client.get("/api/v1/demo/membership", headers=admin).json() == {
        "userId": admin_id, "isPremium": False, "isAdmin": True
    }


def test_non_admin_cannot_read_accounts_or_grant_premium_even_to_self(client, db):
    email = str(uuid4()) + "@example.test"
    member_id = register(client, email)
    member = login(client, email)
    assert client.get("/api/v1/demo/accounts", headers=member).status_code == 403
    assert client.put(
        f"/api/v1/demo/accounts/{member_id}/premium", headers=member,
        json={"isPremium": True},
    ).status_code == 403
    assert client.put(
        f"/api/v1/demo/accounts/{member_id}/premium", json={"isPremium": True},
    ).status_code == 401
    assert db.get(DemoMembership, member_id) is None


def test_payload_cannot_grant_roles_and_admin_receives_validation_errors(client):
    email = str(uuid4()) + "@example.test"
    member_id = register(client, email)
    member = login(client, email)
    client.app.state.demo_admin_emails = {email}
    assert client.put(
        f"/api/v1/demo/accounts/{member_id}/premium", headers=member,
        json={"isPremium": True, "isAdmin": True},
    ).status_code == 422
    assert client.put(
        f"/api/v1/demo/accounts/{uuid4()}/premium", headers=member,
        json={"isPremium": True},
    ).status_code == 404
    assert client.get("/api/v1/demo/accounts?page=0", headers=member).status_code == 422

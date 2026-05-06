from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import JsonStore, new_id


def _sample_accounts() -> list[dict[str, Any]]:
    return [
        {
            "id": "acc_chan",
            "name": "Chan",
            "account": "chan_ac1",
            "password": "chan-password",
            "note": "主力帳號",
            "enabled": True,
        },
        {
            "id": "acc_yuki",
            "name": "Yuki",
            "account": "yuki_ac2",
            "password": "yuki-password",
            "note": "主力帳號",
            "enabled": True,
        },
        {
            "id": "acc_aimee",
            "name": "Aimee",
            "account": "aimee_ac3",
            "password": "aimee-password",
            "note": "備用帳號",
            "enabled": True,
        },
        {
            "id": "acc_tester",
            "name": "Tester",
            "account": "tester_ac4",
            "password": "tester-password",
            "note": "測試帳號",
            "enabled": False,
        },
    ]


class AccountStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self._store = JsonStore(base_dir, "data/accounts.json", _sample_accounts)

    def load_accounts(self) -> list[dict[str, Any]]:
        return list(self._store.read())

    def save_accounts(self, accounts: list[dict[str, Any]]) -> None:
        self._store.write(accounts)

    def add_account(self, account: dict[str, Any]) -> dict[str, Any]:
        accounts = self.load_accounts()
        item = {
            "id": account.get("id") or new_id("acc"),
            "name": account.get("name", "新帳號"),
            "account": account.get("account", ""),
            "password": account.get("password", ""),
            "note": account.get("note", ""),
            "enabled": bool(account.get("enabled", True)),
        }
        accounts.append(item)
        self.save_accounts(accounts)
        return item

    def update_account(self, account_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        accounts = self.load_accounts()
        updated: dict[str, Any] | None = None
        for account in accounts:
            if account["id"] == account_id:
                account.update({key: value for key, value in changes.items() if key != "id"})
                updated = account
                break
        self.save_accounts(accounts)
        return updated

    def delete_account(self, account_id: str) -> bool:
        accounts = self.load_accounts()
        next_accounts = [account for account in accounts if account["id"] != account_id]
        self.save_accounts(next_accounts)
        return len(next_accounts) != len(accounts)

    def get_enabled_accounts(self) -> list[dict[str, Any]]:
        return [account for account in self.load_accounts() if account.get("enabled", True)]

    def account_name(self, account_id: str | None) -> str:
        if not account_id:
            return "未選擇"
        for account in self.load_accounts():
            if account["id"] == account_id:
                return account.get("name") or "未命名"
        return "未選擇"

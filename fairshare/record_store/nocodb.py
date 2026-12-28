"""The tables in NocoDB, over its HTTP API (checked against version 2026.12.0).

What the real NocoDB does, and what follows from it:
- It has no unique columns: insert_once looks first, and only one process writes (ADR-003).
- It ignores unknown columns when saving: the tables are compared at the start.
- Without a token it answers with an empty list instead of an error: every call carries one.
- It returns a checkbox as 0 or 1: decode() turns that back into true or false.
- Each sign-in ends the earlier ones of the same user. The service therefore signs in only to get an
  API token, which stays valid, so it and a person in the browser do not throw each other out.
"""

from threading import Lock
from typing import Any

import httpx

from fairshare.model import SAFE_KEY, Kind, StoreName, Table
from fairshare.record_store.base import (
    DamagedData,
    OutcomeUnknown,
    Row,
    Store,
    StoreUnavailable,
    WrongTables,
)

COLUMN_TYPES = {Kind.LONG_TEXT: "LongText", Kind.LIST: "LongText", Kind.INTEGER: "Number", Kind.BOOLEAN: "Checkbox"}
PAGE = 200
KEPT_TOKENS = 2  # older API tokens of the service are removed
TIMEOUT = httpx.Timeout(4, connect=2)
SETUP_TIMEOUT = httpx.Timeout(60, connect=5)
NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


class NocoDbStore(Store):
    def __init__(
        self, url: str, email: str, password: str, base: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        super().__init__(StoreName.TABLES)
        self._login = {"email": email, "password": password}
        self._base = base
        self._http = httpx.Client(base_url=url, timeout=TIMEOUT, transport=transport)
        self._token = ""
        self._token_lock = Lock()
        self._table_ids: dict[str, str] = {}

    def close(self) -> None:
        self._http.close()

    # --- Start -----------------------------------------------------------------------------------

    def prepare(self) -> None:
        base_id = self._find_base() or self._change("POST", "/api/v2/meta/bases/", {"title": self._base})["id"]
        self._table_ids = self._find_tables(base_id)
        for entity in self.entities:
            if entity.table.name not in self._table_ids:
                self._create(base_id, entity.table)
        self._table_ids = self._find_tables(base_id)
        for entity in self.entities:
            self._compare(entity.table)

    def _find_base(self) -> str | None:
        found = [b["id"] for b in self._list("/api/v2/meta/bases/") if b["title"] == self._base]
        if len(found) > 1:
            raise WrongTables("Two bases in NocoDB have the name in FAIRSHARE_BASE.")
        return found[0] if found else None

    def _find_tables(self, base_id: str) -> dict[str, str]:
        return {t["title"]: t["id"] for t in self._list(f"/api/v2/meta/bases/{base_id}/tables")}

    def _create(self, base_id: str, table: Table) -> None:
        columns = [{"title": "Id", "column_name": "id", "uidt": "ID"}]
        columns += [
            {"title": name, "column_name": name, "uidt": COLUMN_TYPES.get(column.kind, "SingleLineText")}
            for name, column in table.columns.items()
        ]
        body = {"title": table.name, "table_name": table.name, "columns": columns}
        self._change("POST", f"/api/v2/meta/bases/{base_id}/tables", body)

    def _compare(self, table: Table) -> None:
        meta = self._read(f"/api/v2/meta/tables/{self._table_ids[table.name]}")
        found = {column["title"]: column["uidt"] for column in meta["columns"]}
        for name, column in table.columns.items():
            if found.get(name) != COLUMN_TYPES.get(column.kind, "SingleLineText"):
                raise WrongTables(f"Column {name} of table {table.name} is missing or has another type.")

    def check(self) -> None:
        self._read(self._records(self.entities[0].table), {"limit": 1})

    # --- Records ---------------------------------------------------------------------------------

    def _rows(self, table: Table, wanted: Row) -> list[tuple[Any, Row]]:
        params = {"sort": "Id"}
        if wanted:
            params["where"] = "~and".join(_condition(name, value) for name, value in wanted.items())
        try:
            found = self._list(self._records(table), params)
        except _NotFound:  # the table was made anew; a read may look up its number again
            self._table_ids = self._find_tables(self._find_base() or "")
            found = self._list(self._records(table), params)
        return [(row["Id"], {name: row.get(name) for name in table.columns}) for row in found]

    def _insert(self, table: Table, row: Row) -> None:
        self._change("POST", self._records(table), row)

    def _update(self, table: Table, row_id: Any, row: Row) -> None:
        self._change("PATCH", self._records(table), {"Id": row_id, **row})

    def _delete(self, table: Table, row_id: Any) -> None:
        self._change("DELETE", self._records(table), {"Id": row_id})

    def _records(self, table: Table) -> str:
        if table.name not in self._table_ids:
            raise StoreUnavailable(f"Table {table.name} was not found.")
        return f"/api/v2/tables/{self._table_ids[table.name]}/records"

    # --- Calls -----------------------------------------------------------------------------------

    def _list(self, path: str, params: Row | None = None) -> list[Row]:
        """Reads every page, always in the same order."""
        rows: list[Row] = []
        while True:
            page = self._read(path, {**(params or {}), "limit": PAGE, "offset": len(rows)})
            rows += page["list"]
            if page.get("pageInfo", {}).get("isLastPage", True):
                return rows
            if not page["list"]:
                raise StoreUnavailable("NocoDB returned an empty page before the last one.")

    def _read(self, path: str, params: Row | None = None) -> Any:
        try:
            response = self._send("GET", path, params=params)
        except httpx.TransportError as error:
            raise StoreUnavailable("NocoDB does not answer.") from error
        if response.status_code == 404:
            raise _NotFound("NocoDB does not know this table.")
        if response.status_code != 200:
            raise StoreUnavailable(f"NocoDB refused a read with status {response.status_code}.")
        return _json(response, StoreUnavailable)

    def _change(self, method: str, path: str, body: Row) -> Any:
        timeout = SETUP_TIMEOUT if "/meta/" in path else TIMEOUT
        try:
            response = self._send(method, path, json=body, timeout=timeout)
        except NOT_SENT as error:
            raise StoreUnavailable("NocoDB cannot be reached.") from error
        except httpx.TransportError as error:
            raise OutcomeUnknown("NocoDB did not say whether it saved.") from error
        if response.status_code >= 500:
            raise OutcomeUnknown(f"NocoDB failed with status {response.status_code}.")
        if response.status_code != 200:
            raise StoreUnavailable(f"NocoDB refused a change with status {response.status_code}.")
        return _json(response, OutcomeUnknown)

    def _send(self, method: str, path: str, **options: Any) -> httpx.Response:
        token = self._token or self._new_token("")
        response = self._http.request(method, path, headers={"xc-token": token}, **options)
        if response.status_code == 401:  # nothing was done, so asking again is safe
            token = self._new_token(token)
            response = self._http.request(method, path, headers={"xc-token": token}, **options)
        return response

    def _new_token(self, refused: str) -> str:
        with self._token_lock:
            if self._token == refused:
                for _ in range(3):  # somebody else may sign in between two of these calls
                    token = self._fetch_token()
                    if token:
                        self._token = token
                        return token
                raise StoreUnavailable("NocoDB refused the sign-in of the service.")
            return self._token

    def _fetch_token(self) -> str | None:
        """Signs in and makes an API token for this base. NocoDB never shows an earlier one again."""
        name = f"FairShare service: {self._base}"
        try:
            answer = self._http.post("/api/v1/auth/user/signin", json=self._login)
            if answer.status_code != 200:
                raise StoreUnavailable("NocoDB refused the sign-in of the service.")
            headers = {"xc-auth": _json(answer, StoreUnavailable)["token"]}
            answer = self._http.get("/api/v1/tokens", headers=headers, params={"limit": 1000})
            if answer.status_code != 200:
                return None
            earlier = [found["id"] for found in _json(answer, StoreUnavailable)["list"] if found["description"] == name]
            for token_id in sorted(earlier)[:-KEPT_TOKENS]:
                self._http.delete(f"/api/v1/tokens/{token_id}", headers=headers)
            answer = self._http.post("/api/v1/tokens", headers=headers, json={"description": name})
            return _json(answer, StoreUnavailable)["token"] if answer.status_code == 200 else None
        except httpx.TransportError as error:
            raise StoreUnavailable("NocoDB does not answer.") from error


class _NotFound(StoreUnavailable):
    """The table number is not known any more."""


def _condition(name: str, value: Any) -> str:
    if value is None:
        return f"({name},blank)"
    if not SAFE_KEY.fullmatch(str(value)):  # commas and brackets would change the question
        raise DamagedData(f"A value for {name} cannot be looked up in NocoDB.")
    return f"({name},eq,{value})"


def _json(response: httpx.Response, problem: type[Exception]) -> Any:
    try:
        return response.json()
    except ValueError as error:
        raise problem("NocoDB gave an answer that is not JSON.") from error

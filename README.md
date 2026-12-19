# Library REST API (Django + Django REST Framework)

The same library as the desktop app, served as JSON over HTTP. Books and magazines
live in one catalogue, members borrow and return them, and a late return comes back
with the fee worked out for that item kind.

It mirrors the Java Swing library app written for the OOP course
(https://github.com/mahmoud7refaat/library-management-system). That repository stays a
pure Java project; the API lives here on its own.

---

## 1. Run it

From the root of this repository:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_demo --with-user    # 5 sample items + a staff login
python manage.py runserver
```

`seed_demo` prints the password of the staff user `librarian` once, and only when it
creates the user. Save it, then change it before this goes anywhere real.

Open <http://127.0.0.1:8000/api/> in a browser: DRF's browsable API lets you click
through the endpoints without curl.

## 2. The endpoints

| Method | Path | Who | What |
|--------|------|-----|------|
| GET | `/api/items/` | anyone | list the catalogue (filter, search, order, paginate) |
| POST | `/api/items/` | logged in | add a book or a magazine |
| GET | `/api/items/{id}/` | anyone | one item |
| PATCH | `/api/items/{id}/` | logged in | edit it |
| DELETE | `/api/items/{id}/` | staff | remove it |
| POST | `/api/items/{id}/borrow/` | logged in | lend it: `{"member_name": "Sara Ahmed"}` |
| POST | `/api/items/{id}/return/` | logged in | take it back, get the fee |
| GET | `/api/items/overdue/` | anyone | everything late right now |
| GET | `/api/loans/` | anyone | borrowing history |
| GET | `/api/loans/open/` | anyone | items still out |
| POST | `/api/auth/token/` | username + password | get a token |
| GET/POST | `/api/auth/` | browser session | log in / out for the browsable API |
| GET | `/api/` | anyone | index of the collections |
| GET | `/admin/` | staff | Django admin over the same tables |

### Filters on `/api/items/`

```
?kind=book|magazine        ?year=2018            ?borrowed_by=Sara Ahmed
?search=bloch              searches title, author, publisher, isbn
?ordering=-year            id, title, year, created_at
?page=2&page_size=25       page_size is capped at 50
```

## 3. Try it with curl

```bash
# anyone can read
curl "http://127.0.0.1:8000/api/items/?kind=book&ordering=-year"

# a token for the staff user
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/token/ \
  -d "username=librarian&password=THE-PASSWORD-SEED-DEMO-PRINTED" | jq -r .token)

# add a book
curl -s -X POST http://127.0.0.1:8000/api/items/ \
  -H "Authorization: Token $TOKEN" -H "Content-Type: application/json" \
  -d '{"kind":"book","title":"Clean Code","author":"Robert C. Martin","year":2008,"isbn":"978-0132350884","pages":464}'

# lend it
curl -s -X POST http://127.0.0.1:8000/api/items/6/borrow/ \
  -H "Authorization: Token $TOKEN" -H "Content-Type: application/json" \
  -d '{"member_name":"Mona"}'

# take it back (the answer carries days_kept, days_late and fee)
curl -s -X POST http://127.0.0.1:8000/api/items/6/return/ \
  -H "Authorization: Token $TOKEN" -H "Content-Type: application/json" -d '{}'
```

A return answers like this:

```json
{
  "item": 1,
  "item_title": "Effective Java",
  "item_type": "Book",
  "member_name": "Sara Ahmed",
  "days_kept": 20,
  "days_late": 6,
  "fee": "12.00"
}
```

## 4. The rules are the same as the desktop app

| Item kind | Loan period | Late fee | Where |
|-----------|-------------|----------|-------|
| Book | 14 days | 2.00 EGP per late day | `Item.LOAN_PERIOD_DAYS`, `Item.LATE_FEE_PER_DAY` |
| Magazine | 7 days | 1.00 EGP per late day | same two dictionaries |

`Item.days_late()` and `Item.late_fee()` are written once and answer differently for
each kind, which is the same idea as the polymorphic `calculateLateFee(int)` in the
Java code. Money is a `Decimal`, never a float, so 6 late days is exactly `"12.00"`.

Refusals carried over from the Java setters:

- title, author, publisher and ISBN cannot be blank
- year must be between 1000 and next year
- pages and issue number must be at least 1
- an item that is already out cannot be borrowed again
- an item that is not out cannot be returned
- a member name cannot be blank
- a return date cannot be before the borrow date, and neither date may be in the future

## 5. Where each course topic lives

| Topic | File |
|-------|------|
| Models, one shared rule with per-kind answers | `library/models.py` |
| Serializers, per-kind validation, read-only loan state | `library/serializers.py` |
| ViewSets, router, custom actions (`borrow`, `return`, `overdue`) | `library/views.py`, `library/urls.py` |
| Authentication: token and session | `config/settings.py`, `/api/auth/token/` |
| Permissions: read for all, write for members, delete for staff | `library/views.py` (`get_permissions`) |
| Pagination with `page_size` | `library/pagination.py` |
| Filtering, search and ordering | `DEFAULT_FILTER_BACKENDS` + viewset fields |
| Throttling (60/min anonymous, 240/min user, env-tunable) | `config/settings.py` |
| Tests | `library/tests/` |

## 6. Tests

```bash
python manage.py test library
```

57 tests, all passing. They cover the fee arithmetic at the edges (exactly on time,
one day late, 20 days held), the validation refusals, borrow/return over HTTP,
token authentication, who may write and who may delete, the filters, search,
ordering, pagination, the overdue endpoint and the loan history.

## 7. Settings you can change

| Variable | Default | Meaning |
|----------|---------|---------|
| `DJANGO_SECRET_KEY` | dev placeholder | set a real one before deploying |
| `DJANGO_DEBUG` | `1` | set to `0` in production |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | comma-separated host names |
| `API_ANON_RATE` | `60/min` | throttle for anonymous callers |
| `API_USER_RATE` | `240/min` | throttle for logged-in callers |

## 8. Not included

- reminders when an item is due (the API tells you `due_date` and `days_late_today`)
- reservations or a waiting list
- a member table: `member_name` is free text, exactly like the desktop app
- swapping SQLite for PostgreSQL, which is a `DATABASES` change and nothing else

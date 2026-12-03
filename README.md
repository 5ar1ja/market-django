## Products application

The products application manages:

- Categories and nested categories.
- Brands and optional brand logos.
- Products, prices and stock.
- Product images.
- Product attributes and their values.

All six models are registered in Django Admin.
The admin includes search, filters, automatic slug filling,
and inline forms for product images and attribute values.

[Products ER diagram](docs/products-erd.md)

### Local verification

From the market_catalog_API directory, using the project's
virtual environment:

    python manage.py check
    python manage.py migrate
    python manage.py createsuperuser
    python manage.py runserver

Open http://127.0.0.1:8000/admin/ and sign in.

## Products Endterm

API prefix: `/api/products/v1/`

Resources:
- categories
- brands
- products
- product-images
- product-attributes
- product-attribute-values

Catalog data can be read publicly.
Only active staff users can create, update and delete catalog data.

Additional actions:
- POST products/{id}/adjust-stock
- POST product-images/{id}/set-main

Languages: en, ru, kk.
Authenticated users use preferred_language.
Anonymous requests use Accept-Language.

Redis:
- DB 1: cache and rate limiting
- DB 2: Celery broker

Run from market_catalog_API:

```powershell
python manage.py migrate
python manage.py compile_catalog_translations
python manage.py runserver
```

Run worker in a separate terminal:

```powershell
celery -A settings worker --loglevel=info --pool=solo
```

Run one Beat process in another terminal:

```powershell
celery -A settings beat --loglevel=info
```

Background tasks:
- notify_low_stock: notify active staff about low product stock
- expire_products: disable expired product publications
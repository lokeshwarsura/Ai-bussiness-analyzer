"""Which kind of file is this, and what is in each column?

The rows are invented and the layouts are typical ones. Only the Shopify headings
are confirmed by its help pages. A wrong suggestion always fails. A missing one
fails where the answer below names it: `may_miss` lists what a person must choose.
"""

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from app.imports.datasets import DATASETS
from app.imports.reader import open_book
from app.imports.recognise import look

FILES = Path(__file__).parents[1] / "files"


@dataclass
class Layout:
    content: str | bytes
    kind: str | None
    columns: dict[str, str] = field(default_factory=dict)
    may_miss: dict[str, str] = field(default_factory=dict)
    name: str = "file.csv"
    heading_row: int = 1


def lines(*rows: str) -> str:
    return "\n".join(rows) + "\n"


LAYOUTS = {
    "shopify": Layout(
        (FILES / "shopify_orders.csv").read_bytes(),
        "sales",
        {
            "order_id": "Name",
            "order_date": "Created at",
            "quantity": "Lineitem quantity",
            "product": "Lineitem sku",
            "unit_price": "Lineitem price",
            "status": "Financial Status",
            "cancelled_on": "Cancelled at",
            "currency": "Currency",
        },
    ),
    "amazon orders": Layout(
        (FILES / "amazon_orders.txt").read_bytes(),
        "sales",
        {
            "order_id": "amazon-order-id",
            "order_date": "purchase-date",
            "quantity": "quantity",
            "product": "sku",
            "status": "order-status",
            "channel": "sales-channel",
            "currency": "currency",
        },
        # The price of the units together, or of one? Its name does not say.
        {"amount": "item-price"},
        name="orders.txt",
    ),
    "two currencies": Layout(
        (FILES / "two_currencies.csv").read_bytes(),
        "sales",
        {"order_id": "Order ID", "currency": "Currency", "order_date": "Date", "product": "SKU"}
        | {"quantity": "Qty", "amount": "Amount"},
    ),
    "online retail": Layout(
        lines(
            "InvoiceNo,StockCode,Description,Quantity,InvoiceDate,UnitPrice,CustomerID,Country",
            "536365,85123A,WHITE LANTERN,6,12/1/2025 8:26,2.55,17850,United Kingdom",
            "536366,22633,HAND WARMER,6,12/1/2025 8:28,1.85,17850,United Kingdom",
        ),
        "sales",
        {
            "order_id": "InvoiceNo",
            "product": "StockCode",
            "quantity": "Quantity",
            "order_date": "InvoiceDate",
            "unit_price": "UnitPrice",
            "customer_id": "CustomerID",
            "region": "Country",
        },
    ),
    "short names": Layout(
        lines(
            "Bill No,Order Dt,Item Code,Qty,Rate,Total Price (INR),Cust ID",
            "B-1,03-04-2026,CHAI,2,50,100,C1",
            "B-2,14-04-2026,CUP,1,300,300,C2",
        ),
        "sales",
        {
            "order_id": "Bill No",
            "order_date": "Order Dt",
            "product": "Item Code",
            "quantity": "Qty",
            "unit_price": "Rate",
            "amount": "Total Price (INR)",
            "customer_id": "Cust ID",
        },
    ),
    "a register with title rows": Layout(
        lines(
            "Harbour Traders,,,,,,",
            "Sales Register,,,,,,",
            '"1-Apr-2026 to 30-Apr-2026",,,,,,',
            ",,,,,,",
            "Date,Voucher No.,Party Code,Item,Quantity,Rate,Amount",
            "3-Apr-2026,SI/1,P1,Chai,2,50.00,100.00",
            "4-Apr-2026,SI/2,P2,Cup,1,300.00,300.00",
            "Grand Total,,,,3,,400.00",
        ),
        "sales",
        {
            "order_date": "Date",
            "order_id": "Voucher No.",
            "product": "Item",
            "quantity": "Quantity",
            "unit_price": "Rate",
            "amount": "Amount",
        },
        {"customer_id": "Party Code"},
        heading_row=5,
    ),
    # The layout of a well-known practice file, with other values. It has no order numbers.
    "sales without order numbers": Layout(
        lines(
            "Product_ID,Sale_Date,Sales_Rep,Region,Sales_Amount,Quantity_Sold,Product_Category,"
            "Unit_Cost,Unit_Price,Customer_Type,Discount,Payment_Method,Sales_Channel",
            "1001,2026-02-03,Ann,North,540,6,Food,50,100,Returning,0.1,Cash,Online",
            "1002,2026-04-21,Ann,West,300,3,Food,60,100,New,0,Cash,Retail",
        ),
        "sales",
        {
            "product": "Product_ID",
            "order_date": "Sale_Date",
            "quantity": "Quantity_Sold",
            "amount": "Sales_Amount",
            "unit_price": "Unit_Price",
            "unit_cost": "Unit_Cost",
            "discount": "Discount",
            "region": "Region",
            "channel": "Sales_Channel",
        },
    ),
    # The same kind of columns, and nothing says that these were sold.
    "goods that moved": Layout(
        lines("Date,Item Code,Quantity,Amount", "2026-02-03,TEA,5,500", "2026-02-04,CUP,1,200"),
        None,
    ),
    "a list of purchases without numbers": Layout(
        lines(
            "Purchase Date,Supplier,Item Code,Quantity Sold,Amount",
            "2026-02-03,S1,TEA,5,500",
        ),
        None,
    ),
    "superstore with orders": Layout(
        lines(
            "Row ID,Order ID,Order Date,Ship Date,Ship Mode,Customer ID,Customer Name,Segment,"
            "Country,City,State,Postal Code,Region,Product ID,Category,Sub-Category,Product Name,"
            "Sales,Quantity,Discount,Profit",
            "1,CA-1,11/8/2025,11/11/2025,Second Class,CG-1,Ann Lee,Consumer,United States,"
            "Henderson,Kentucky,42420,South,FUR-1,Furniture,Bookcases,Oak shelf,261.96,2,0,41.91",
        ),
        "sales",
        {
            "order_id": "Order ID",
            "line_number": "Row ID",
            "order_date": "Order Date",
            "customer_id": "Customer ID",
            "region": "Region",
            "product": "Product ID",
            "amount": "Sales",
            "quantity": "Quantity",
            "discount": "Discount",
        },
    ),
    "two order numbers": Layout(
        lines(
            "Order No,Invoice No,Date,SKU,Qty,Net Amount",
            "O1,I1,2026-04-03,CHAI,2,100",
        ),
        "sales",
        {"order_date": "Date", "product": "SKU", "quantity": "Qty", "amount": "Net Amount"},
        {"order_id": "Order No"},
    ),
    "a total that is quantity times price": Layout(
        lines(
            "Order ID,Date,SKU,Qty,Price,Total",
            "O1,2026-04-03,CHAI,2,50,100",
            "O2,2026-04-04,CUP,3,20,60",
        ),
        "sales",
        {
            "order_id": "Order ID",
            "order_date": "Date",
            "product": "SKU",
            "quantity": "Qty",
            "unit_price": "Price",
            "amount": "Total",
        },
    ),
    "a total of something else": Layout(
        lines(
            "Order ID,Date,SKU,Qty,Price,Total",
            "O1,2026-04-03,CHAI,2,50,118",
            "O2,2026-04-04,CUP,3,20,71",
        ),
        "sales",
        {
            "order_id": "Order ID",
            "order_date": "Date",
            "product": "SKU",
            "quantity": "Qty",
            "unit_price": "Price",
        },
        {"amount": "Total"},
    ),
    "a list of invoices": Layout(
        lines(
            "Invoice No,Invoice Date,Customer ID,Invoice Amount",
            "INV-1,2026-04-03,C1,400",
            "INV-2,2026-04-04,C2,300",
        ),
        "sales",
        {"order_id": "Invoice No", "order_date": "Invoice Date", "customer_id": "Customer ID"}
        | {"amount": "Invoice Amount"},
    ),
    "orders with their total and tax": Layout(
        lines(
            "Order Number,Order Date,Order Status,Subtotal,Tax,Order Total",
            "1001,2026-04-03,completed,400,72,472",
            "1002,2026-04-04,refunded,300,54,354",
        ),
        "sales",
        {"order_id": "Order Number", "order_date": "Order Date", "status": "Order Status"},
        {"amount": "one of two"},
    ),
    "orders with how many items they have": Layout(
        lines(
            "Order Number,Order Date,Quantity,Order Total",
            "1001,2026-04-03,3,472",
            "1002,2026-04-04,1,354",
        ),
        "sales",
        {"order_id": "Order Number", "order_date": "Order Date", "amount": "Order Total"},
    ),
    # These have a number, a date and an amount, like a list of orders.
    "a bank statement": Layout(
        lines(
            "Transaction ID,Transaction Date,Description,Amount",
            "T1,2026-04-03,Rent,-20000",
            "T2,2026-04-04,Deposit,5000",
        ),
        None,
    ),
    "a register of purchases": Layout(
        lines(
            "Bill Number,Bill Date,Supplier Name,Bill Amount",
            "B1,2026-04-03,Harbour Traders,4000",
            "B2,2026-04-04,Pine Works,300",
        ),
        None,
    ),
    "a date column with words": Layout(
        lines(
            "Order ID,Date,Sold on,SKU,Qty,Amount",
            "O1,Monday,2026-04-06,CHAI,2,100",
            "O2,Tuesday,2026-04-07,CUP,1,300",
        ),
        "sales",
        {
            "order_id": "Order ID",
            "order_date": "Sold on",
            "product": "SKU",
            "quantity": "Qty",
            "amount": "Amount",
        },
    ),
    "tab separated and lower case": Layout(
        lines("orderid\torderdate\tsku\tqty\tamount", "1\t2026-04-03\tCHAI\t2\t100"),
        "sales",
        {
            "order_id": "orderid",
            "order_date": "orderdate",
            "product": "sku",
            "quantity": "qty",
            "amount": "amount",
        },
        name="orders.tsv",
    ),
    "telephone customers": Layout(
        lines(
            "customerID,gender,SeniorCitizen,Partner,tenure,PhoneService,Contract,MonthlyCharges,"
            "TotalCharges,Churn",
            "7590-A,Female,0,Yes,1,No,Month-to-month,29.85,29.85,No",
        ),
        "customers",
        {"customer_id": "customerID"},
    ),
    "a customer list": Layout(
        lines(
            "Customer Number,First Name,Last Name,Joined,State,Customer Type",
            "C1,Asha,Rao,2025-01-31,Goa,Retail",
        ),
        "customers",
        {
            "customer_id": "Customer Number",
            "signup_date": "Joined",
            "region": "State",
            "segment": "Customer Type",
        },
    ),
    "a price list": Layout(
        lines("SKU,Title,Product Category,Cost Price,MRP", "CHAI,Masala chai,Drinks,20,50"),
        "products",
        {"product_id": "SKU", "name": "Title", "category": "Product Category"}
        | {"unit_cost": "Cost Price"},
    ),
    "subscriptions": Layout(
        lines(
            "Subscriber ID,Plan Name,Subscribed On,Cancelled On,Monthly Price (USD)",
            "S1,Gold,2025-01-31,,10",
        ),
        "subscriptions",
        {
            "customer_id": "Subscriber ID",
            "plan": "Plan Name",
            "start_date": "Subscribed On",
            "end_date": "Cancelled On",
            "price": "Monthly Price (USD)",
        },
    ),
    "adverts of several platforms": Layout(
        lines(
            "Day,Platform,Campaign Name,Cost,Impressions,Clicks,Conversions,Conversion Value",
            "2026-04-03,Google,Spring,100.50,1000,50,3,900",
        ),
        "marketing",
        {
            "spend_date": "Day",
            "channel": "Platform",
            "campaign": "Campaign Name",
            "spend": "Cost",
            "impressions": "Impressions",
            "clicks": "Clicks",
            "conversions": "Conversions",
            "attributed_revenue": "Conversion Value",
        },
    ),
    "adverts of one platform": Layout(
        lines(
            "Day,Campaign name,Amount spent (INR),Impressions,Link clicks,Results",
            "2026-04-03,Spring,100.50,1000,50,3",
        ),
        "marketing",
        {
            "spend_date": "Day",
            "campaign": "Campaign name",
            "spend": "Amount spent (INR)",
            "impressions": "Impressions",
            "clicks": "Link clicks",
            "conversions": "Results",
        },
    ),
    "reviews": Layout(
        lines("SKU,Stars,Review,Posted On", "CHAI,5,Lovely and warm,2026-04-03"),
        "reviews",
        {"product": "SKU", "rating": "Stars", "body": "Review", "review_date": "Posted On"},
    ),
    # Products and their reviews in one file. Only the person knows which they want.
    "amazon products with reviews": Layout(
        lines(
            "product_id,product_name,category,discounted_price,rating,rating_count,review_content",
            'B07,Cable,Cables,₹399,4.2,"24,269",Works well',
        ),
        None,
    ),
    "hindi headings": Layout(
        lines("ऑर्डर संख्या,तारीख,मात्रा,राशि", "1,2026-04-03,2,100"),
        None,
    ),
    "a survey": Layout(
        lines(
            "gender,age,Investment_Avenues,Mutual_Funds,Gold,Objective,Duration,Source",
            "Female,34,Yes,1,6,Capital Appreciation,1-3 years,Newspapers",
        ),
        None,
    ),
    "people and what they spent": Layout(
        lines(
            "ID;Year_Birth;Education;Income;Dt_Customer;MntWines;NumWebPurchases;Response",
            "5524;1957;Graduation;58138;2012-09-04;635;8;1",
        ),
        None,
    ),
    "weekly totals": Layout(
        lines("Store,Dept,Date,Weekly_Sales,IsHoliday", "1,1,2025-02-05,24924.5,FALSE"), None
    ),
    "sales without orders or dates": Layout(
        lines(
            "Ship Mode,Segment,Country,City,State,Region,Category,Sales,Quantity,Discount,Profit",
            "Second Class,Consumer,United States,Henderson,Kentucky,South,Furniture,261.96,2,0,41",
        ),
        None,
    ),
    "a pivot by week": Layout(lines("Product_Code,W0,W1,W2", "P1,11,12,10"), None),
    "shops": Layout(lines("Store,Type,Size", "1,A,151315"), None),
}


@pytest.mark.parametrize("name", LAYOUTS)
def test_the_type_and_the_columns(name: str):
    expected = LAYOUTS[name]
    content = expected.content
    found = look(
        open_book(expected.name, content.encode() if isinstance(content, str) else content)
    )
    assert found.table.heading_row == expected.heading_row
    assert found.dataset == expected.kind, found.guesses
    if expected.kind is None:
        return
    allowed = expected.columns | expected.may_miss
    wrong = {key: column for key, column in found.mapping.items() if allowed.get(key) != column}
    assert not wrong
    assert expected.columns.items() <= found.mapping.items()


@pytest.mark.parametrize("kind", DATASETS)
def test_our_own_templates_are_recognised(kind: str):
    """A file filled in from the template must need no choices at all."""
    fields = DATASETS[kind].fields
    row = {
        "date": "2026-04-03",
        "money": "100",
        "currency": "INR",
        "quantity": "1",
        "count": "3",
        "rating": "4",
    }
    buffer = io.StringIO()
    csv.writer(buffer).writerows(
        [[item.label for item in fields], [row.get(item.kind, "A-1") for item in fields]]
    )
    found = look(open_book("template.csv", buffer.getvalue().encode()))
    assert found.dataset == kind
    assert found.mapping == {item.key: item.label for item in fields}


def test_columns_that_could_both_be_meant_are_shown():
    found = look(open_book("a.csv", LAYOUTS["two order numbers"].content.encode()))
    assert found.unclear == {"order_id": ["Order No", "Invoice No"]}


def test_a_total_beside_a_net_total_is_a_question():
    till = b"Bill No,Date,Item,Units,Total,Net Total\nB1,2026-04-01,Tea,2,220,200\n"
    found = look(open_book("till.csv", till))
    assert found.dataset == "sales"
    assert found.unclear == {"amount": ["Total", "Net Total"]}


def test_an_unknown_file_says_what_each_type_lacks():
    found = look(open_book("a.csv", LAYOUTS["weekly totals"].content.encode()))
    sales = next(guess for guess in found.guesses if guess.dataset == "sales")
    assert "Order ID" in sales.missing
    assert not sales.fits


def test_a_price_that_can_mean_two_things_is_shown_and_not_suggested():
    found = look(open_book("a.txt", LAYOUTS["amazon orders"].content))
    assert found.unclear == {"amount": ["item-price"], "unit_price": ["item-price"]}


def test_a_file_that_nearly_fits_better_is_not_taken_for_something_else():
    """Orders without an amount also have all that a product list needs."""
    content = "Order ID,Order Date,Quantity,Customer ID,SKU,Product Name\n1,2026-04-03,2,C1,A,Tea\n"
    found = look(open_book("a.csv", content.encode()))
    assert found.dataset is None


def test_two_possible_types_are_both_offered():
    found = look(open_book("a.csv", LAYOUTS["amazon products with reviews"].content.encode()))
    assert {guess.dataset for guess in found.guesses if guess.fits} == {"products", "reviews"}

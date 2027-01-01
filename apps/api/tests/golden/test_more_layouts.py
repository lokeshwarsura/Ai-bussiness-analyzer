"""More layouts: exports of other systems, headings with mistakes, other languages.

Like in test_recognition, the rows are invented and the layouts are typical ones. A
wrong suggestion always fails.
"""

import pytest

from app.imports.reader import open_book
from app.imports.recognise import look
from tests.golden.test_recognition import Layout, lines

LAYOUTS = {
    # --- Shops, tills and payment services ---
    "items of a till": Layout(
        lines(
            "Date,Time,Category,Item,Qty,Price Point Name,SKU,Gross Sales,Discounts,Net Sales,Tax,"
            "Transaction ID,Payment ID,Event Type,Location,Customer ID,Customer Name",
            "2026-04-01,10:22:11,Coffee,Latte,2,Regular,LAT,$10.00,-$1.00,$9.00,$0.45,tx1,p1,"
            "Payment,Main St,C1,Ann",
            "2026-04-01,10:25:11,Tea,Chai,1,Regular,CHA,$4.00,$0.00,$4.00,$0.20,tx2,p2,Payment,"
            "Main St,,",
        ),
        "sales",
        {
            "order_id": "Transaction ID",
            "order_date": "Date",
            "category": "Category",
            "product": "SKU",
            "product_name": "Item",
            "quantity": "Qty",
            "amount": "Net Sales",
            "discount": "Discounts",
            "region": "Location",
            "customer_id": "Customer ID",
        },
    ),
    "a till without product codes": Layout(
        lines(
            "Date,Item,Qty,SKU,Net Sales,Transaction ID",
            "2026-04-01,Latte,2,,9.00,tx1",
            "2026-04-01,Chai,1,,4.00,tx2",
        ),
        "sales",
        {
            "order_id": "Transaction ID",
            "order_date": "Date",
            "product": "Item",
            "quantity": "Qty",
            "amount": "Net Sales",
        },
    ),
    "orders of an auction site": Layout(
        lines(
            "Order Number,Buyer Username,Buyer Name,Item Number,Item Title,Custom Label,Quantity,"
            "Sold For,Shipping And Handling,Total Price,Payment Method,Sale Date,Paid On Date",
            "11-22,ann1,Ann,3001,Lamp,LMP,1,$20.00,$5.00,$25.00,PayPal,Apr-13-26,Apr-13-26",
            "11-23,bob1,Bob,3002,Vase,VAS,2,$15.00,$5.00,$35.00,PayPal,Apr-14-26,Apr-14-26",
        ),
        "sales",
        {
            "order_id": "Order Number",
            "order_date": "Sale Date",
            "customer_id": "Buyer Username",
            "line_number": "Item Number",
            "product": "Custom Label",
            "product_name": "Item Title",
            "quantity": "Quantity",
            "payment_method": "Payment Method",
        },
    ),
    "payments that are no customer list": Layout(
        lines(
            "id,Created date (UTC),Amount,Currency,Description,Fee,Status,Customer ID",
            "ch_1,2026-04-13 10:20,20.00,usd,Plan A,0.88,Paid,cus_1",
            "ch_2,2026-04-14 10:20,30.00,usd,Plan B,1.17,Paid,cus_2",
        ),
        None,
    ),
    "orders of a food service": Layout(
        lines(
            "Restaurant name,City,Order ID,Order Placed At,Order Status,Items in order,"
            "Bill subtotal,Packaging charges,Total,Customer ID",
            'Cafe,Delhi,501,"11:38 PM, April 10 2026",Delivered,1 x Pizza,400,20,420,c1',
            'Cafe,Delhi,502,"11:40 PM, April 11 2026",Delivered,2 x Pizza,800,20,820,c2',
        ),
        "sales",
        {
            "order_id": "Order ID",
            "order_date": "Order Placed At",
            "status": "Order Status",
            "region": "City",
            "customer_id": "Customer ID",
        },
    ),
    "checks of a restaurant": Layout(
        lines(
            "Location,Order Id,Order #,Order Date,Server,Item Id,SKU,Menu Item,Sales Category,"
            "Gross Price,Discount,Net Price,Qty,Tax,Void?",
            "Main,9001,1,4/13/26 7:28 PM,Ann,I1,,Burger,Food,12.00,0.00,12.00,1,1.00,FALSE",
            "Main,9002,2,4/13/26 8:28 PM,Bob,I2,,Fries,Food,10.00,0.00,10.00,2,0.80,TRUE",
        ),
        "sales",
        {
            "order_id": "Order Id",
            "order_date": "Order Date",
            "salesperson": "Server",
            "product": "Item Id",
            "product_name": "Menu Item",
            "category": "Sales Category",
            "discount": "Discount",
            "quantity": "Qty",
            "status": "Void?",
            "region": "Location",
        },
    ),
    "items of a shop with a subtotal": Layout(
        lines(
            "Date,Sale ID,Customer,Employee,Item,Description,Qty,Price,Subtotal,Tax,Total,Cost",
            "2026-04-13,1,C1,Ravi,TEA,Tea,2,10,20,1,21,12",
            "2026-04-14,2,C2,Mira,CUP,Cup,3,10,30,1.5,31.5,18",
        ),
        "sales",
        {
            "order_id": "Sale ID",
            "order_date": "Date",
            "customer_id": "Customer",
            "salesperson": "Employee",
            "product": "Item",
            "product_name": "Description",
            "quantity": "Qty",
            "unit_price": "Price",
            "amount": "Subtotal",
            "unit_cost": "Cost",
        },
    ),
    # --- India ---
    "a marketplace with returns": Layout(
        lines(
            "Order ID,Order Item ID,Product Title/Description,SKU,Event Type,Order Date,"
            "Item Quantity,Price before discount,Total Discount,Price after discount (Price before"
            " discount-Total discount),Shipping Charges,Final Invoice Amount (Price after"
            " discount+Shipping Charges),Customer's Billing State",
            "OD1,OI1,Mug,MUG,Sale,2026-04-13,1,500,50,450,40,490,Goa",
            "OD2,OI2,Cup,CUP,Return,2026-04-14,2,300,0,300,40,340,Kerala",
        ),
        "sales",
        {
            "order_id": "Order ID",
            "line_number": "Order Item ID",
            "product": "SKU",
            "product_name": "Product Title/Description",
            "status": "Event Type",
            "order_date": "Order Date",
            "quantity": "Item Quantity",
            "discount": "Total Discount",
            "region": "Customer's Billing State",
        },
    ),
    "sub orders": Layout(
        lines(
            "Reason for Credit Entry,Sub Order No,Order Date,Customer State,Product Name,SKU,"
            "Quantity,Supplier Listed Price (Incl. GST + Commission),"
            "Supplier Discounted Price (Incl GST and Commission)",
            "DELIVERED,111_1,2026-04-13,Kerala,Saree,SAR,1,500,450",
            "RTO_COMPLETE,112_1,2026-04-14,Kerala,Kurta,KUR,2,300,280",
        ),
        "sales",
        {
            "order_id": "Sub Order No",
            "order_date": "Order Date",
            "region": "Customer State",
            "product": "SKU",
            "product_name": "Product Name",
            "quantity": "Quantity",
            "status": "Reason for Credit Entry",
        },
    ),
    "a tax report of a marketplace": Layout(
        lines(
            "Invoice Number,Invoice Date,Transaction Type,Order Id,Order Date,Quantity,"
            "Item Description,Asin,Sku,Ship From City,Ship To City,Ship To State,Invoice Amount,"
            "Tax Exclusive Gross,Total Tax Amount,Payment Method Code",
            "IN-1,2026-04-13 10:00:00,Shipment,402-1,2026-04-12 10:00:00,1,Mug,B01,MUG,Pune,"
            "Delhi,DELHI,590,500,90,NB",
            "IN-2,2026-04-14 10:00:00,Refund,402-2,2026-04-13 10:00:00,2,Cup,B02,CUP,Pune,Agra,"
            "UTTAR PRADESH,236,200,36,NB",
        ),
        "sales",
        {
            "order_id": "Order Id",
            "order_date": "Order Date",
            "status": "Transaction Type",
            "quantity": "Quantity",
            "product": "Sku",
            "product_name": "Item Description",
            "region": "Ship To State",
            "payment_method": "Payment Method Code",
        },
    ),
    "a tax return": Layout(
        lines(
            "GSTIN/UIN of Recipient,Receiver Name,Invoice Number,Invoice date,Invoice Value,"
            "Place Of Supply,Reverse Charge,Invoice Type,Rate,Taxable Value,Cess Amount",
            "27A,Ann,INV-1,13-Apr-26,1180,27-Maharashtra,N,Regular,18,1000,0",
            "27B,Bob,INV-2,14-Apr-26,590,27-Maharashtra,N,Regular,18,500,0",
        ),
        "sales",
        {
            "order_id": "Invoice Number",
            "order_date": "Invoice date",
            "region": "Place Of Supply",
        },
    ),
    "a rate that is a tax": Layout(
        lines(
            "Invoice No,Invoice Date,Item,Qty,Rate,Taxable Value",
            "1,13/04/2026,Tea,2,18,1000",
            "2,14/04/2026,Cup,1,5,500",
        ),
        "sales",
        {
            "order_id": "Invoice No",
            "order_date": "Invoice Date",
            "product": "Item",
            "quantity": "Qty",
            "amount": "Taxable Value",
        },
    ),
    "a rate that is a price": Layout(
        lines(
            "Invoice No,Invoice Date,Item,Qty,Rate,Taxable Value",
            "1,13/04/2026,Tea,2,18,36",
            "2,14/04/2026,Cup,3,5,15",
        ),
        "sales",
        {
            "order_id": "Invoice No",
            "order_date": "Invoice Date",
            "product": "Item",
            "quantity": "Qty",
            "unit_price": "Rate",
            "amount": "Taxable Value",
        },
    ),
    "a voucher register with units": Layout(
        lines(
            "Date,Particulars,Voucher Type,Voucher No.,Quantity,Rate,Value,Gross Total",
            "1-Apr-26,Ann Traders,Sales,1,2 Nos,50.00/Nos,100.00,118.00",
            "2-Apr-26,Bob Stores,Sales,2,3 Nos,50.00/Nos,150.00,177.00",
        ),
        "sales",
        {"order_id": "Voucher No.", "order_date": "Date"},
    ),
    # --- Adverts, customers, products, subscriptions, reviews ---
    "adverts with a reporting period": Layout(
        lines(
            "Reporting starts,Reporting ends,Campaign name,Results,Impressions,Cost per results,"
            "Amount spent (INR),Link clicks,Purchases conversion value",
            "2026-04-13,2026-04-13,Spring,3,1000,166,500,50,1500",
        ),
        "marketing",
        {
            "spend_date": "Reporting starts",
            "campaign": "Campaign name",
            "conversions": "Results",
            "impressions": "Impressions",
            "spend": "Amount spent (INR)",
            "clicks": "Link clicks",
            "attributed_revenue": "Purchases conversion value",
        },
    ),
    "adverts with words in brackets": Layout(
        lines(
            "Start Date (in UTC),Campaign Name,Currency,Total Spent,Impressions,"
            "Clicks (destination),Conversions",
            "4/13/2026,Brand,INR,500,1000,50,3",
        ),
        "marketing",
        {
            "spend_date": "Start Date (in UTC)",
            "campaign": "Campaign Name",
            "currency": "Currency",
            "spend": "Total Spent",
            "impressions": "Impressions",
            "clicks": "Clicks (destination)",
            "conversions": "Conversions",
        },
    ),
    "customers of a web shop": Layout(
        lines(
            "Customer ID,First Name,Last Name,Email,Default Address City,"
            "Default Address Province Code,Total Spent,Total Orders,Tags",
            "7001,Ann,Lee,a@example.test,Pune,MH,300.00,2,vip",
        ),
        "customers",
        {"customer_id": "Customer ID", "region": "Default Address Province Code"},
    ),
    "products with variants": Layout(
        lines(
            "Handle,Title,Vendor,Product Category,Type,Published,Variant SKU,Variant Inventory Qty,"
            "Variant Price,Cost per item,Status",
            "mug,Mug,Us,Home,Mugs,true,MUG,5,150,90,active",
        ),
        "products",
        {
            "product_id": "Variant SKU",
            "name": "Title",
            "category": "Product Category",
            "unit_cost": "Cost per item",
        },
    ),
    "subscriptions of a payment service": Layout(
        lines(
            "id,Customer ID,Plan,Quantity,Currency,Interval,Amount,Status,Created (UTC),"
            "Start Date (UTC),Current Period End (UTC),Ended At (UTC)",
            "sub_1,cus_1,Pro,1,usd,month,20.00,active,2026-01-13 10:20,2026-01-13 10:20,"
            "2026-05-13 10:20,",
            "sub_2,cus_2,Pro,1,usd,month,20.00,canceled,2026-01-14 10:20,2026-01-14 10:20,"
            "2026-04-14 10:20,2026-04-14 10:20",
        ),
        "subscriptions",
        {
            "customer_id": "Customer ID",
            "plan": "Plan",
            "currency": "Currency",
            "price": "Amount",
            "start_date": "Start Date (UTC)",
            "end_date": "Ended At (UTC)",
        },
    ),
    "reviews with a title": Layout(
        lines(
            "title,body,rating,review_date,reviewer_name,product_id,product_handle",
            "Great,Lovely mug,5,2026-04-13 10:20:11 UTC,Ann,7001,mug",
        ),
        "reviews",
        {
            "product": "product_id",
            "body": "body",
            "rating": "rating",
            "review_date": "review_date",
        },
    ),
    "reviews of a company": Layout(
        lines(
            "Review Id,Review Created (UTC),Review Title,Review Content,Review Stars",
            "r1,2026-04-13 10:20:11,Good,Lovely shop,5",
        ),
        "reviews",
        {
            "body": "Review Content",
            "rating": "Review Stars",
            "review_date": "Review Created (UTC)",
        },
    ),
    # --- Headings as people write them ---
    "spelling mistakes": Layout(
        lines(
            "Oder ID,Oder Date,Prodcut,Catagory,Quanity,Unit Prize,Ammount,Custmer ID",
            "1,13/04/2026,Tea,Drinks,2,10,20,C1",
            "2,14/04/2026,Cup,Ware,3,10,30,C2",
        ),
        "sales",
        {
            "order_id": "Oder ID",
            "order_date": "Oder Date",
            "product": "Prodcut",
            "category": "Catagory",
            "quantity": "Quanity",
            "unit_price": "Unit Prize",
            "amount": "Ammount",
            "customer_id": "Custmer ID",
        },
    ),
    "more than one": Layout(
        lines("Order IDs,Order Dates,Product Names,Quantities,Amounts", "1,13/04/2026,Tea,2,20"),
        "sales",
        {
            "order_id": "Order IDs",
            "order_date": "Order Dates",
            "product": "Product Names",
            "quantity": "Quantities",
            "amount": "Amounts",
        },
    ),
    "units and words around the names": Layout(
        lines(
            "Bill No.,Order Date & Time,Item Name,Qty (Nos),Price/Unit,Amount in Rs.",
            "1,13/04/2026 10:20,Tea,2,10,20",
            "2,14/04/2026 11:20,Cup,3,10,30",
        ),
        "sales",
        {
            "order_id": "Bill No.",
            "order_date": "Order Date & Time",
            "product": "Item Name",
            "quantity": "Qty (Nos)",
            "unit_price": "Price/Unit",
            "amount": "Amount in Rs.",
        },
    ),
    "columns of a database": Layout(
        lines(
            "order_id,order_created_at,product_id,product_category_name,order_item_quantity,"
            "item_unit_price,order_item_total,customer_unique_id,customer_state",
            "1,2026-04-13T10:20:00Z,P1,Tea,2,10,20,C1,SP",
            "2,2026-04-14T10:20:00Z,P2,Cups,3,10,30,C2,RJ",
        ),
        "sales",
        {
            "order_id": "order_id",
            "order_date": "order_created_at",
            "product": "product_id",
            "category": "product_category_name",
            "quantity": "order_item_quantity",
            "unit_price": "item_unit_price",
            "amount": "order_item_total",
            "customer_id": "customer_unique_id",
            "region": "customer_state",
        },
    ),
    "a shop with short codes": Layout(
        lines(
            "Txn Date,Txn Time,Txn ID,SKU Code,SKU Name,Units,MRP,Selling Price,Net Value,"
            "Cashier Name",
            "13/04/2026,10:20,1,T1,Tea,2,12,10,20,Ann",
            "14/04/2026,11:20,2,C1,Cup,3,12,10,30,Bob",
        ),
        "sales",
        {
            "order_id": "Txn ID",
            "order_date": "Txn Date",
            "product": "SKU Code",
            "product_name": "SKU Name",
            "quantity": "Units",
            "unit_price": "Selling Price",
            "amount": "Net Value",
            "salesperson": "Cashier Name",
        },
    ),
    # --- Other languages ---
    "german": Layout(
        lines(
            "Bestell-Nr.;Bestelldatum;Artikelnummer;Artikel;Menge;Einzelpreis;Gesamtpreis;"
            "Kundennummer;Zahlungsart",
            "1;13.04.2026;T1;Tee;2;10,00;20,00;K1;Karte",
            "2;14.04.2026;C1;Tasse;3;10,00;30,00;K2;Bar",
        ),
        "sales",
        {
            "order_id": "Bestell-Nr.",
            "order_date": "Bestelldatum",
            "product": "Artikelnummer",
            "product_name": "Artikel",
            "quantity": "Menge",
            "unit_price": "Einzelpreis",
            "amount": "Gesamtpreis",
            "customer_id": "Kundennummer",
            "payment_method": "Zahlungsart",
        },
    ),
    "french": Layout(
        lines(
            "Numéro de commande;Date de commande;Produit;Quantité;Prix unitaire;Montant",
            "1;13/04/2026;Thé;2;10,00;20,00",
            "2;14/04/2026;Tasse;3;10,00;30,00",
        ),
        "sales",
        {
            "order_id": "Numéro de commande",
            "order_date": "Date de commande",
            "product": "Produit",
            "quantity": "Quantité",
            "unit_price": "Prix unitaire",
            "amount": "Montant",
        },
    ),
    "spanish": Layout(
        lines(
            "Número de factura;Fecha;Producto;Cantidad;Precio unitario;Importe;Vendedor",
            "1;13/04/2026;Té;2;10,00;20,00;Ana",
            "2;14/04/2026;Taza;3;10,00;30,00;Luis",
        ),
        "sales",
        {
            "order_id": "Número de factura",
            "order_date": "Fecha",
            "product": "Producto",
            "quantity": "Cantidad",
            "unit_price": "Precio unitario",
            "amount": "Importe",
            "salesperson": "Vendedor",
        },
    ),
    "portuguese": Layout(
        lines(
            "Número do pedido;Data do pedido;Produto;Quantidade;Preço unitário;Valor total",
            "1;13/04/2026;Chá;2;10,00;20,00",
            "2;14/04/2026;Copo;3;10,00;30,00",
        ),
        "sales",
        {
            "order_id": "Número do pedido",
            "order_date": "Data do pedido",
            "product": "Produto",
            "quantity": "Quantidade",
            "unit_price": "Preço unitário",
            "amount": "Valor total",
        },
    ),
    "hindi": Layout(
        lines(
            "बिल नंबर,दिनांक,उत्पाद,मात्रा,दर,राशि",
            "1,13/04/2026,चाय,2,10,20",
            "2,14/04/2026,कप,3,10,30",
        ),
        "sales",
        {
            "order_id": "बिल नंबर",
            "order_date": "दिनांक",
            "product": "उत्पाद",
            "quantity": "मात्रा",
            "unit_price": "दर",
            "amount": "राशि",
        },
    ),
    "japanese": Layout(
        lines(
            "注文番号,注文日,商品コード,商品名,数量,単価,金額",
            "1,2026/04/13,T1,茶,2,10,20",
            "2,2026/04/14,C1,器,3,10,30",
        ),
        "sales",
        {
            "order_id": "注文番号",
            "order_date": "注文日",
            "product": "商品コード",
            "product_name": "商品名",
            "quantity": "数量",
            "unit_price": "単価",
            "amount": "金額",
        },
    ),
    # --- What the company bought, planned or counted, and did not sell ---
    "bills of a vendor": Layout(
        lines("Bill No,Bill Date,Vendor Name,Item,Qty,Rate,Amount", "1,13/04/2026,T,Tea,20,6,120"),
        None,
    ),
    "bills of a supplier with items": Layout(
        lines("Bill No,Bill Date,Supplier,Item,Qty,Rate,Amount", "1,13/04/2026,T,Tea,20,6,120"),
        None,
    ),
    "offers": Layout(
        lines("Quote No,Quote Date,Customer,Item,Qty,Price,Amount", "1,13/04/2026,C1,Tea,2,10,20"),
        None,
    ),
    "how many orders each day had": Layout(
        lines("Date,Orders,Customers,Revenue", "13/04/2026,12,10,2000", "14/04/2026,9,9,1500"),
        None,
    ),
    "won deals": Layout(
        lines(
            "Opportunity Owner,Account Name,Stage,Amount,Close Date,Created Date,Lead Source",
            "Ravi,Ann Co,Closed Won,5000,13/04/2026,01/03/2026,Web",
        ),
        None,
    ),
}


@pytest.mark.parametrize("name", LAYOUTS)
def test_the_type_and_the_columns(name: str):
    expected = LAYOUTS[name]
    found = look(open_book("file.csv", expected.content.encode()))
    assert found.dataset == expected.kind, found.guesses
    if expected.kind:
        assert found.mapping == expected.columns


def unclear(name: str) -> dict[str, list[str]]:
    return look(open_book("file.csv", LAYOUTS[name].content.encode())).unclear


def test_the_right_amount_is_left_to_the_person():
    """Each of these can be with or without tax, or the price of one."""
    after = "Price after discount (Price before discount-Total discount)"
    final = "Final Invoice Amount (Price after discount+Shipping Charges)"
    assert unclear("a marketplace with returns")["amount"] == [after, final]
    assert unclear("a tax return") == {"amount": ["Invoice Value", "Taxable Value"]}
    assert unclear("orders of a food service") == {"amount": ["Bill subtotal", "Total"]}
    assert unclear("a tax report of a marketplace")["amount"] == [
        "Invoice Amount",
        "Tax Exclusive Gross",
    ]
    assert unclear("orders of an auction site")["amount"] == ["Sold For"]


def test_a_kind_of_entry_is_only_used_if_it_says_what_does_not_count():
    """A column called Transaction Type can also say how somebody paid."""
    head = "Invoice No,Invoice Date,Item,Qty,Amount,Transaction Type\n"
    how = look(open_book("a.csv", (head + "1,2026-04-13,Tea,2,20,Online\n").encode()))
    what = look(open_book("a.csv", (head + "1,2026-04-13,Tea,2,20,Credit Note\n").encode()))
    assert "status" not in how.mapping
    assert what.mapping["status"] == "Transaction Type"


def test_a_chosen_type_shows_the_columns_that_could_be_meant():
    """Nobody knows these headings, but only one column has dates."""
    content = "Ref X,When it was,What,How many,Sum paid\nA1,13/04/2026,Tea,2,20\n"
    found = look(open_book("a.csv", content.encode()), "sales")
    assert found.unclear["order_date"] == ["When it was"]

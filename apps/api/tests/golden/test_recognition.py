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
            "product_name": "Lineitem name",
            "payment_method": "Payment Method",
            "channel": "Source",
            "salesperson": "Employee",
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
            "product_name": "product-name",
            "region": "ship-state",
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
            "product_name": "Description",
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
            "category": "Product_Category",
            "salesperson": "Sales_Rep",
            "customer_type": "Customer_Type",
            "payment_method": "Payment_Method",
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
            "product_name": "Product Name",
            "category": "Category",
            "customer_type": "Segment",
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
    "headings in a language that we do not know": Layout(
        lines("ஆர்டர் எண்,தேதி,அளவு,தொகை", "1,2026-04-03,2,100"),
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
    # --- Layouts of shops, tills and practice files that many people start with ---
    "a supermarket till": Layout(
        lines(
            "Invoice ID,Branch,City,Customer type,Gender,Product line,Unit price,Quantity,Tax 5%,"
            "Total,Date,Time,Payment,cogs,gross margin percentage,gross income,Rating",
            "750-1,A,Pune,Member,F,Beauty,50.2,7,17.57,368.97,1/5/2025,13:08,Card,351.4,4.76,17.57,9",
            "226-3,C,Goa,Normal,F,Gadgets,15.28,5,3.82,80.22,3/8/2025,10:29,Cash,76.4,4.76,3.82,9.6",
        ),
        "sales",
        {
            "order_id": "Invoice ID",
            "order_date": "Date",
            "quantity": "Quantity",
            "unit_price": "Unit price",
            "category": "Product line",
            "customer_type": "Customer type",
            "payment_method": "Payment",
            "region": "City",
            "channel": "Branch",
        },
        # The Total has tax in it, and "cogs" is only quantity times price.
    ),
    "a shop that sells by category": Layout(
        lines(
            "Transaction ID,Date,Customer ID,Gender,Age,Product Category,Quantity,Price per Unit,"
            "Total Amount",
            "1,2025-11-24,CUST1,Male,34,Beauty,3,50,150",
            "2,2025-02-27,CUST2,Female,26,Clothing,2,500,1000",
        ),
        "sales",
        {
            "order_id": "Transaction ID",
            "order_date": "Date",
            "customer_id": "Customer ID",
            "category": "Product Category",
            "quantity": "Quantity",
            "unit_price": "Price per Unit",
            "amount": "Total Amount",
        },
    ),
    "a coffee shop": Layout(
        lines(
            "transaction_id,transaction_date,transaction_time,transaction_qty,store_id,"
            "store_location,product_id,unit_price,product_category,product_type,product_detail",
            "1,2025-01-01,07:06:11,2,5,Market Road,32,3,Coffee,Filter coffee,Filter coffee large",
            "2,2025-01-01,07:08:56,2,5,Market Road,57,3.1,Tea,Chai,Spicy chai large",
        ),
        "sales",
        {
            "order_id": "transaction_id",
            "order_date": "transaction_date",
            "quantity": "transaction_qty",
            "product": "product_id",
            "product_name": "product_detail",
            "category": "product_category",
            "unit_price": "unit_price",
            "region": "store_location",
        },
    ),
    "orders of a model shop": Layout(
        lines(
            "ORDERNUMBER,QUANTITYORDERED,PRICEEACH,ORDERLINENUMBER,SALES,ORDERDATE,STATUS,QTR_ID,"
            "PRODUCTLINE,MSRP,PRODUCTCODE,CUSTOMERNAME,CITY,STATE,COUNTRY,TERRITORY,DEALSIZE",
            "10107,30,95.7,2,2871,2/24/2025,Shipped,1,Bikes,95,S1,Land,Goa,GA,India,South,Small",
            "10121,34,81.35,5,2765.9,5/7/2025,Shipped,2,Bikes,95,S1,Reims,Pune,MH,India,West,Small",
        ),
        "sales",
        {
            "order_id": "ORDERNUMBER",
            "line_number": "ORDERLINENUMBER",
            "order_date": "ORDERDATE",
            "product": "PRODUCTCODE",
            "category": "PRODUCTLINE",
            "quantity": "QUANTITYORDERED",
            "unit_price": "PRICEEACH",
            "amount": "SALES",
            "status": "STATUS",
            "region": "TERRITORY",
        },
        {"customer_id": "CUSTOMERNAME"},
    ),
    "sales of several countries": Layout(
        lines(
            "Region,Country,Item Type,Sales Channel,Order Priority,Order Date,Order ID,Ship Date,"
            "Units Sold,Unit Price,Unit Cost,Total Revenue,Total Cost,Total Profit",
            "Asia,India,Snacks,Offline,H,5/28/2025,6691,6/27/2025,10,255.25,159.5,2552.5,1595,957.5",
            "Europe,Spain,Cereal,Online,C,8/22/2025,9638,9/15/2025,20,205.75,117.25,4115,2345,1770",
        ),
        "sales",
        {
            "order_id": "Order ID",
            "order_date": "Order Date",
            "category": "Item Type",
            "quantity": "Units Sold",
            "unit_price": "Unit Price",
            "unit_cost": "Unit Cost",
            "amount": "Total Revenue",
            "region": "Region",
            "channel": "Sales Channel",
        },
    ),
    # Nothing here is called a product, and a unit price never is that of an order.
    "a pizza shop": Layout(
        lines(
            "pizza_id,order_id,pizza_name_id,quantity,order_date,order_time,unit_price,total_price,"
            "pizza_size,pizza_category,pizza_name",
            "1,1,plain_m,1,1/1/2025,11:38:36,13.25,13.25,M,Classic,The Plain",
            "2,2,green_m,2,1/1/2025,11:57:40,16,32,M,Classic,The Green",
        ),
        None,
    ),
    # Units times "UnitCost" is the Total, so that is what the customer paid for one.
    "office supplies": Layout(
        lines(
            "OrderDate,Region,Rep,Item,Units,UnitCost,Total",
            "1/6/2025,East,Jonas,Pencil,95,1.99,189.05",
            "1/23/2025,Central,Kim,Binder,50,19.99,999.50",
        ),
        "sales",
        {
            "order_date": "OrderDate",
            "region": "Region",
            "salesperson": "Rep",
            "product": "Item",
            "quantity": "Units",
            "unit_price": "UnitCost",
            "amount": "Total",
        },
    ),
    "a sales team": Layout(
        lines(
            "Sales Person,Country,Product,Date,Amount,Boxes Shipped",
            'Jehu,UK,Mint bar,04-Jan-26,"$5,320",180',
            'Vani,India,Dark bar,01-Aug-26,"$7,896",94',
        ),
        "sales",
        {
            "salesperson": "Sales Person",
            "region": "Country",
            "product": "Product",
            "order_date": "Date",
            "amount": "Amount",
            "quantity": "Boxes Shipped",
        },
    ),
    "sales with a seller and no number": Layout(
        lines(
            "Date,Salesperson,Customer,Product,Category,Units,Price,Revenue,Cost,Profit,Region",
            "2026-04-03,Meera,Harbour,Chai,Drinks,2,50,100,40,60,West",
            "2026-04-04,Arun,Pine,Cup,Goods,1,300,300,120,180,East",
        ),
        "sales",
        {
            "order_date": "Date",
            "salesperson": "Salesperson",
            "customer_id": "Customer",
            "product": "Product",
            "category": "Category",
            "quantity": "Units",
            "unit_price": "Price",
            "amount": "Revenue",
            "unit_cost": "Cost",
            "region": "Region",
        },
    ),
    "a restaurant till": Layout(
        lines(
            "Bill No,Bill Date,Table,Waiter,Item,Category,Qty,Rate,Amount,Discount,Net Amount,GST,"
            "Payment Mode",
            "501,03-04-2026,T4,Ravi,Dosa,Food,2,80,160,0,160,8,UPI",
            "502,03-04-2026,T1,Sita,Coffee,Drinks,1,40,40,4,36,1.8,Cash",
        ),
        "sales",
        {
            "order_id": "Bill No",
            "order_date": "Bill Date",
            "salesperson": "Waiter",
            "product": "Item",
            "category": "Category",
            "quantity": "Qty",
            "unit_price": "Rate",
            "discount": "Discount",
            # The Amount less the Discount, so this one is what was paid.
            "amount": "Net Amount",
            "payment_method": "Payment Mode",
        },
    ),
    "an amount and a net amount": Layout(
        lines(
            "Order ID,Date,SKU,Qty,Amount,Net Amount",
            "O1,2026-04-03,CHAI,2,118,100",
            "O2,2026-04-04,CUP,1,354,300",
        ),
        "sales",
        {"order_id": "Order ID", "order_date": "Date", "product": "SKU", "quantity": "Qty"},
        {"amount": "one of two"},
    ),
    "orders of a web shop": Layout(
        lines(
            "Order Number,Order Status,Order Date,City (Billing),Payment Method Title,"
            "Order Total Amount,SKU,Item #,Item Name,Quantity (- Refund),Item Cost,Discount Amount",
            "1001,Completed,2026-04-03 10:15,Pune,UPI,590,CHAI,1,Masala chai,2,250,0",
            "1002,Processing,2026-04-04 11:20,Goa,Card,354,CUP,1,Cup,1,300,0",
        ),
        "sales",
        {
            "order_id": "Order Number",
            "order_date": "Order Date",
            "status": "Order Status",
            "product": "SKU",
            "line_number": "Item #",
            "product_name": "Item Name",
            "quantity": "Quantity (- Refund)",
            "discount": "Discount Amount",
            "payment_method": "Payment Method Title",
            "region": "City (Billing)",
        },
        {"unit_price": "Item Cost"},
    ),
    "items sold at a till": Layout(
        lines(
            "Date,Time,Time Zone,Category,Item,Qty,Price Point Name,SKU,Gross Sales,Discounts,"
            "Net Sales,Tax,Transaction ID,Payment ID,Event Type,Location,Customer ID,Customer Name",
            "2026-04-03,10:15,IST,Drinks,Chai,2,,CHAI,100.00,0.00,100.00,5,T1,P1,Payment,Main,C1,Asha",
            "2026-04-03,10:20,IST,Goods,Cup,1,,CUP,300.00,-30.00,270.00,15,T2,P2,Payment,Main,,",
        ),
        "sales",
        {
            "order_id": "Transaction ID",
            "order_date": "Date",
            "product": "SKU",
            "product_name": "Item",
            "category": "Category",
            "quantity": "Qty",
            "amount": "Net Sales",
            "discount": "Discounts",
            "customer_id": "Customer ID",
            "region": "Location",
        },
    ),
    "invoices with their items": Layout(
        lines(
            "Invoice Date,Invoice ID,Invoice Number,Invoice Status,Customer ID,Customer Name,"
            "Currency Code,SubTotal,Total,Balance,Item Name,SKU,Quantity,Item Price,"
            "Discount Amount,Item Total,Sales person",
            "2026-04-03,98001,INV-1,Closed,C1,Harbour,INR,400,472,0,Chai,CHAI,4,100,0,400,Meera",
            "2026-04-04,98002,INV-2,Sent,C2,Pine,INR,300,354,354,Cup,CUP,1,300,0,300,Arun",
        ),
        "sales",
        {
            "order_date": "Invoice Date",
            "status": "Invoice Status",
            "customer_id": "Customer ID",
            "currency": "Currency Code",
            "product": "SKU",
            "product_name": "Item Name",
            "quantity": "Quantity",
            # Quantity times Item Price is the Item Total, which says what both are.
            "unit_price": "Item Price",
            "amount": "Item Total",
            "discount": "Discount Amount",
            "salesperson": "Sales person",
        },
        {"order_id": "one of two"},
    ),
    "orders of a marketplace": Layout(
        lines(
            "Order Item ID,Order ID,Order Date,Invoice Number,Product Title,SKU,Event Type,"
            "Item Quantity,Price before discount,Total Discount,Price after discount,"
            "Shipping Charges,Final Invoice Amount",
            "OI:1,OD1,2026-04-03,F1,Oak shelf,SKU1,Sale,1,1000,100,900,40,940",
            "OI:2,OD2,2026-04-04,F2,Lamp,SKU2,Sale,2,500,0,500,0,500",
        ),
        "sales",
        {
            "order_id": "Order ID",
            "line_number": "Order Item ID",
            "order_date": "Order Date",
            "product": "SKU",
            "product_name": "Product Title",
            "quantity": "Item Quantity",
            "discount": "Total Discount",
        },
        # Of one unit or of all? Its name does not say.
        {"amount": "Price after discount"},
    ),
    "vouchers with a quantity": Layout(
        lines(
            "Date,Particulars,Voucher Type,Voucher No.,Quantity,Value,Gross Total",
            "1-Apr-26,Harbour Traders,Sales,1,10 pcs,500.00,590.00",
            "2-Apr-26,Pine Works,Sales,2,4 pcs,1200.00,1416.00",
        ),
        "sales",
        {"order_id": "Voucher No.", "order_date": "Date"},
        {"amount": "one of two"},
    ),
    "sales by product and service": Layout(
        lines(
            "Transaction date,Transaction type,Num,Product/Service full name,Memo/Description,"
            "Quantity,Sales price,Amount,Balance",
            "04/03/2026,Invoice,1001,Chai,,2,50.00,100.00,100.00",
            "04/14/2026,Invoice,1002,Cup,,1,300.00,300.00,400.00",
        ),
        "sales",
        {
            "order_date": "Transaction date",
            "product": "Product/Service full name",
            "quantity": "Quantity",
            "unit_price": "Sales price",
            "amount": "Amount",
        },
        {"order_id": "Num"},
    ),
    "a sale report by party": Layout(
        lines(
            "Date,Invoice No,Party Name,Transaction Type,Total Amount,Payment Type,Balance Due",
            "03/04/2026,1,Harbour Traders,Sale,590,Cash,0",
            "14/04/2026,2,Pine Works,Sale,354,UPI,354",
        ),
        "sales",
        {
            "order_id": "Invoice No",
            "order_date": "Date",
            "amount": "Total Amount",
            "payment_method": "Payment Type",
        },
        {"customer_id": "Party Name"},
    ),
    # One row for each thing that somebody bought. How many is for the person to say.
    "sales without a quantity": Layout(
        lines(
            "Customer Reference ID,Item Purchased,Purchase Amount (USD),Date Purchase,"
            "Review Rating,Payment Method",
            "4018,Handbag,4619,05-02-2026,,Credit Card",
            "4115,Tunic,2456,21-07-2026,2,Credit Card",
        ),
        "sales",
        {
            "customer_id": "Customer Reference ID",
            "product": "Item Purchased",
            "amount": "Purchase Amount (USD)",
            "order_date": "Date Purchase",
            "payment_method": "Payment Method",
        },
        {"quantity": "typed for the whole file"},
    ),
    "what people bought, without dates": Layout(
        lines(
            "Customer ID,Age,Gender,Item Purchased,Category,Purchase Amount (USD),Location,Size,"
            "Season,Review Rating,Payment Method",
            "1,55,Male,Blouse,Clothing,53,Kentucky,L,Winter,3.1,Credit Card",
        ),
        None,
    ),
    "a stock list": Layout(
        lines(
            "SKU,Item Name,Category,Quantity on hand,Reorder level,Unit Cost,Warehouse",
            "CHAI,Masala chai,Drinks,120,40,20,Pune",
        ),
        "products",
        {"product_id": "SKU", "name": "Item Name", "category": "Category"}
        | {"unit_cost": "Unit Cost"},
    ),
    "products of a web shop": Layout(
        lines(
            "ID,Type,SKU,Name,Published,Short description,Stock,Regular price,Categories,Tags",
            "11,simple,CHAI,Masala chai,1,,120,50,Drinks,",
        ),
        "products",
        {"product_id": "SKU", "name": "Name", "category": "Categories"},
    ),
    "adverts with short headings": Layout(
        lines(
            "Campaign,Campaign status,Day,Currency code,Cost,Impr.,Clicks,Conversions,Conv. value",
            "Spring,Enabled,2026-04-03,INR,100.50,1000,50,3,900",
        ),
        "marketing",
        {
            "campaign": "Campaign",
            "spend_date": "Day",
            "currency": "Currency code",
            "spend": "Cost",
            "impressions": "Impr.",
            "clicks": "Clicks",
            "conversions": "Conversions",
            "attributed_revenue": "Conv. value",
        },
    ),
    "reviews of a marketplace": Layout(
        lines(
            "reviewerID,asin,reviewerName,overall,reviewText,summary,reviewTime",
            "A1,B07,Ann,5,Lovely and warm,Great,2026-04-03",
        ),
        "reviews",
        {
            "product": "asin",
            "rating": "overall",
            "body": "reviewText",
            "review_date": "reviewTime",
        },
    ),
    # Every review is of the same app, so no column says which.
    "reviews of one app": Layout(
        lines(
            "reviewId,userName,content,score,thumbsUpCount,at,appVersion",
            "r1,Ann,Works well every day,5,0,2026-04-03 10:15:00,1.0",
        ),
        "reviews",
        {"body": "content", "rating": "score"},
        {"product": "typed for the whole file"},
    ),
    "accounts with a plan": Layout(
        lines(
            "account_id,plan_tier,signup_date,start_date,end_date,mrr_amount,is_trial,churn_flag",
            "A-1,Pro,2025-01-02,2025-01-05,,490,False,False",
        ),
        "subscriptions",
        {
            "customer_id": "account_id",
            "plan": "plan_tier",
            "start_date": "start_date",
            "end_date": "end_date",
            "price": "mrr_amount",
        },
    ),
    # --- Files that are not about sales, whatever columns they share with them ---
    "stock that moved": Layout(
        lines(
            "Date,Movement Type,SKU,Quantity,Unit Cost,Warehouse,Reference",
            "2026-04-03,Receipt,CHAI,120,20,Pune,GRN-1",
        ),
        None,
    ),
    "expenses": Layout(
        lines(
            "Date,Category,Vendor,Description,Amount,Payment Method",
            "2026-04-03,Rent,Landlord,April,20000,Bank Transfer",
            "2026-04-04,Travel,Cabs,Client visit,540,Card",
        ),
        None,
    ),
    "expenses for a client": Layout(
        lines(
            "Date,Client,Category,Description,Amount",
            "2026-04-03,Harbour,Travel,Taxi to the client,540",
        ),
        None,
    ),
    "staff": Layout(
        lines(
            "Employee ID,Name,Department,Joining Date,Salary,Region",
            "E1,Meera,Sales,2024-01-05,40000,West",
        ),
        None,
    ),
    "orders to suppliers": Layout(
        lines(
            "PO Number,PO Date,Supplier,Item Code,Quantity,Unit Price,Amount",
            "PO1,2026-04-03,Harbour Traders,CHAI,100,20,2000",
        ),
        None,
    ),
    "goods returned": Layout(
        lines(
            "Return ID,Order ID,Return Date,SKU,Quantity,Reason,Refund Amount",
            "R1,O1,2026-04-09,CHAI,1,Damaged,50",
        ),
        None,
    ),
    "shipments": Layout(
        lines(
            "Shipment ID,Order ID,Ship Date,SKU,Quantity,Carrier,Weight",
            "S1,O1,2026-04-04,CHAI,2,Fast Post,1.2",
        ),
        None,
    ),
    "targets": Layout(
        lines(
            "Salesperson,Region,Month,Target,Achieved",
            "Meera,West,2026-04-01,500000,420000",
        ),
        None,
    ),
    "contacts": Layout(
        lines(
            "Record ID,First Name,Last Name,Email,Create Date,Lifecycle Stage,City",
            "1,Asha,Rao,a@example.test,2026-01-03,Customer,Pune",
        ),
        None,
    ),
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


def test_one_unit_proves_nothing_about_a_price():
    """With a quantity of 1 in every row, the price of one and of all are the same."""
    content = b"Order ID,Date,SKU,Qty,Item Price,Item Total\nO1,2026-04-03,CHAI,1,50,50\n"
    found = look(open_book("a.csv", content))
    assert found.unclear == {"amount": ["Item Price", "Item Total"], "unit_price": ["Item Price"]}


def test_a_number_that_can_be_of_the_order_or_of_the_row_is_a_question():
    content = LAYOUTS["sales by product and service"].content
    assert look(open_book("a.csv", content.encode())).unclear == {"order_id": ["Num"]}


def test_a_name_is_offered_as_the_customer_and_not_chosen():
    """Two people can have the same name, so that is for the person to decide."""
    content = b"Order ID,Date,Customer Name,SKU,Qty,Amount\nO1,2026-04-03,Asha,CHAI,2,100\n"
    assert look(open_book("a.csv", content)).unclear == {"customer_id": ["Customer Name"]}


@pytest.mark.parametrize("heading", ["Product Name", "Item Description", "Product title"])
def test_a_name_is_the_product_when_there_is_no_code(heading: str):
    content = f"Order ID,Date,{heading},Qty,Amount\nO1,2026-04-03,Chai,2,100\n"
    found = look(open_book("a.csv", content.encode()))
    assert found.mapping["product"] == heading
    assert "product_name" not in found.mapping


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

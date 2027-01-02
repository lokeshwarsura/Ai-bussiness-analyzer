"""What the columns of a sales file are called in other languages.

Only names with one meaning are here. The Spanish "Estado" can be a status or a
state, and the French "Nombre" is a number where the Spanish one is a name, so a
person has to choose those.
"""

# The English name, and how others write it.
HEADINGS: dict[str, tuple[str, ...]] = {
    # --- Orders and invoices ---
    "order number": (
        *("Bestellnummer", "Bestell-Nr.", "Auftragsnummer", "Auftrags-Nr."),
        *("Numéro de commande", "Numéro commande", "N° de commande", "N° commande"),
        *("Número de pedido", "Nº de pedido", "N.º de pedido", "Nº pedido"),
        *("Número do pedido", "Nº do pedido", "Código do pedido", "ID del pedido"),
        *("Numero ordine", "Numero d'ordine", "N. ordine", "Ordernummer", "Bestelnummer"),
        *("注文番号", "注文ID", "受注番号", "ऑर्डर संख्या", "ऑर्डर नंबर", "ऑर्डर आईडी"),
    ),
    "order": ("Bestellung", "Auftrag", "Commande", "Pedido", "Ordine", "Bestelling"),
    "invoice number": (
        *("Rechnungsnummer", "Rechnungs-Nr.", "Belegnummer", "Beleg-Nr."),
        *("Numéro de facture", "Numéro facture", "N° de facture", "N° facture"),
        *("Número de factura", "Nº de factura", "Nº factura", "Número da fatura"),
        *("Número da nota fiscal", "Numero fattura", "N. fattura", "Factuurnummer"),
        *("請求書番号", "伝票番号", "बिल नंबर", "बिल संख्या", "चालान नंबर", "चालान संख्या"),
    ),
    "invoice": ("Rechnung", "Facture", "Factura", "Fatura", "Fattura", "Factuur"),
    # --- Days ---
    "date": ("Datum", "Fecha", "Data", "日付", "年月日", "दिनांक", "तारीख", "तिथि"),
    "day": ("Jour", "Giorno"),
    "order date": (
        *("Bestelldatum", "Auftragsdatum", "Date de commande", "Date de la commande"),
        *("Fecha de pedido", "Fecha del pedido", "Data do pedido", "Data ordine"),
        *("Data dell'ordine", "Orderdatum", "Besteldatum", "注文日", "注文日時", "受注日"),
        *("ऑर्डर तिथि", "ऑर्डर दिनांक", "ऑर्डर की तारीख"),
    ),
    "invoice date": (
        *("Rechnungsdatum", "Date de facture", "Date de la facture", "Date facture"),
        *("Fecha de factura", "Fecha factura", "Data da fatura", "Data fattura"),
        *("Factuurdatum", "請求日", "बिल दिनांक", "बिल तिथि", "चालान दिनांक"),
    ),
    "sale date": (
        *("Verkaufsdatum", "Date de vente", "Fecha de venta", "Data da venda"),
        *("Data vendita", "Verkoopdatum", "販売日", "売上日", "बिक्री की तारीख"),
    ),
    # --- What was sold ---
    "product": ("Produkt", "Produit", "Producto", "Produto", "Prodotto", "商品", "製品", "उत्पाद"),
    "item": ("Artikel", "Artículo", "Artigo", "Articolo", "वस्तु", "सामान"),
    "product code": (
        *("Artikelnummer", "Artikel-Nr.", "Art.-Nr.", "Artikelcode", "Produktnummer"),
        *("Code produit", "Code article", "Référence produit", "Código de producto"),
        *("Código del producto", "Código de artículo", "Código do produto"),
        *("Codice prodotto", "Codice articolo", "Productcode", "商品コード", "商品番号"),
        *("商品ID", "品番", "उत्पाद कोड"),
    ),
    "product name": (
        *("Produktname", "Artikelname", "Artikelbezeichnung", "Produktbezeichnung"),
        *("Nom du produit", "Nom de l'article", "Nombre del producto", "Nombre de producto"),
        *("Nome do produto", "Nome prodotto", "Nome del prodotto", "Productnaam"),
        *("Artikelnaam", "商品名", "製品名", "品名", "उत्पाद का नाम", "उत्पाद नाम"),
    ),
    "description": (
        *("Bezeichnung", "Beschreibung", "Désignation", "Descripción", "Descrição"),
        *("Descrizione", "Omschrijving", "विवरण"),
    ),
    "category": (
        *("Kategorie", "Warengruppe", "Catégorie", "Categoría", "Categoria", "Categorie"),
        *("カテゴリ", "カテゴリー", "分類", "श्रेणी"),
    ),
    "quantity": (
        *("Menge", "Anzahl", "Stückzahl", "Quantité", "Qté", "Cantidad", "Cant."),
        *("Quantidade", "Qtd", "Qtde", "Quantità", "Q.tà", "Aantal", "Hoeveelheid"),
        *("数量", "個数", "मात्रा"),
    ),
    # --- Money ---
    "unit price": (
        *("Einzelpreis", "Stückpreis", "Prix unitaire", "Prix unit.", "Precio unitario"),
        *("Precio unit.", "Preço unitário", "Valor unitário", "Prezzo unitario"),
        *("Stukprijs", "Eenheidsprijs", "単価", "इकाई मूल्य"),
    ),
    "price": ("Preis", "Prix", "Precio", "Preço", "Prezzo", "Prijs", "価格", "मूल्य", "कीमत"),
    "rate": ("दर",),
    "amount": ("Betrag", "Montant", "Importe", "Monto", "Importo", "Bedrag", "金額", "राशि"),
    "value": ("Valor",),
    "net amount": (
        *("Nettobetrag", "Montant net", "Montant HT", "Importe neto", "Valor líquido"),
        *("Importo netto", "Nettobedrag", "税抜金額"),
    ),
    "gross amount": (
        *("Bruttobetrag", "Montant TTC", "Importe bruto", "Valor bruto", "Importo lordo"),
        *("Brutobedrag", "税込金額"),
    ),
    "total amount": (
        *("Gesamtbetrag", "Montant total", "Importe total", "Monto total", "Valor total"),
        *("Importo totale", "Totaalbedrag", "合計金額", "कुल राशि"),
    ),
    "total price": (
        *("Gesamtpreis", "Prix total", "Precio total", "Preço total", "Prezzo totale"),
        "Totaalprijs",
    ),
    "total": ("Gesamt", "Summe", "Totale", "Totaal", "合計", "कुल"),
    "subtotal": ("Zwischensumme", "Sous-total", "Subtotale", "Subtotaal", "小計"),
    "sales": (
        *("Umsatz", "Chiffre d'affaires", "Ventas", "Vendas", "Vendite", "Omzet"),
        *("売上", "売上高", "बिक्री"),
    ),
    "sales amount": ("Umsatzbetrag", "売上金額", "販売金額", "बिक्री राशि"),
    "discount": (
        *("Rabatt", "Remise", "Réduction", "Descuento", "Desconto", "Sconto", "Korting"),
        *("割引", "値引", "値引き", "छूट"),
    ),
    "tax": (
        *("MwSt", "USt", "Steuer", "TVA", "Impuesto", "Imposto", "Impuestos", "Impostos"),
        *("Imposta", "Btw", "消費税", "税", "कर"),
    ),
    "shipping": (
        *("Versand", "Versandkosten", "Livraison", "Frais de port", "Envío", "Frete"),
        "送料",
    ),
    "cost": ("Kosten", "Coût", "Costo", "Coste", "Custo", "費用", "लागत"),
    "cost price": ("Einkaufspreis", "Prix d'achat", "Precio de costo", "Inkoopprijs", "原価"),
    "currency": ("Währung", "Devise", "Moneda", "Moeda", "Valuta", "通貨", "मुद्रा"),
    # --- Who, where and how ---
    "customer": ("Kunde", "Cliente", "Klant", "顧客", "ग्राहक"),
    "customer number": (
        *("Kundennummer", "Kunden-Nr.", "Kunden-ID", "Numéro client", "N° client"),
        *("Numéro de client", "Code client", "Número de cliente", "Nº de cliente"),
        *("Código de cliente", "Código del cliente", "ID de cliente", "ID del cliente"),
        *("Código do cliente", "ID do cliente", "Codice cliente", "ID cliente"),
        *("Klantnummer", "顧客番号", "顧客コード", "顧客ID", "ग्राहक आईडी", "ग्राहक संख्या"),
    ),
    "customer name": (
        *("Kundenname", "Nom du client", "Nom client", "Nombre del cliente"),
        *("Nombre de cliente", "Nome do cliente", "Nome cliente", "Klantnaam"),
        *("顧客名", "お客様名", "ग्राहक का नाम", "ग्राहक नाम"),
    ),
    "name": ("Nom", "Nome", "Naam", "名前", "नाम"),
    "region": ("Région", "Región", "Região", "Regione", "Regio", "Gebiet", "地域", "क्षेत्र"),
    "state": ("Bundesland", "都道府県", "राज्य"),
    "province": ("Provincia",),
    "city": ("Stadt", "Ville", "Ciudad", "Cidade", "Città", "Stad", "शहर"),
    "country": ("Pays", "País", "Paese", "国", "देश"),
    "branch": ("Filiale", "Sucursal", "支店", "शाखा"),
    "store": ("Magasin", "Tienda", "Loja", "Negozio", "Winkel", "店舗", "दुकान"),
    "store name": ("店舗名",),
    "channel": ("Kanal", "Canal", "Canale", "Kanaal", "チャネル"),
    "sales channel": ("Vertriebskanal", "Canal de vente", "Canal de venta", "Canal de venda"),
    "salesperson": (
        *("Verkäufer", "Vendeur", "Vendedor", "Venditore", "Verkoper", "担当者"),
        *("営業担当", "विक्रेता"),
    ),
    "payment method": (
        *("Zahlungsart", "Zahlungsmethode", "Zahlungsweise", "Mode de paiement"),
        *("Moyen de paiement", "Méthode de paiement", "Método de pago", "Forma de pago"),
        *("Medio de pago", "Forma de pagamento", "Método de pagamento"),
        *("Metodo di pagamento", "Betaalmethode", "Betaalwijze", "支払方法", "支払い方法"),
        *("決済方法", "भुगतान का तरीका", "भुगतान विधि"),
    ),
    "status": ("Statut", "Stato dell'ordine", "ステータス", "状態", "स्थिति"),
    "order status": (
        *("Bestellstatus", "Auftragsstatus", "Statut de la commande", "Statut commande"),
        *("Estado del pedido", "Estado de pedido", "Status do pedido", "Stato ordine"),
        *("Orderstatus", "Bestelstatus", "注文ステータス", "注文状況"),
    ),
    # --- Goods that came in ---
    "supplier": (
        *("Lieferant", "Fournisseur", "Proveedor", "Fornecedor", "Fornitore"),
        *("Leverancier", "仕入先", "आपूर्तिकर्ता"),
    ),
    # --- Adverts ---
    "campaign": ("Kampagne", "Campagne", "Campaña", "Campanha", "Campagna", "キャンペーン"),
    "clicks": ("Klicks", "Clics", "Cliques", "Klikken", "クリック数"),
    "impressions": (
        *("Impressionen", "Impresiones", "Impressões", "Impressioni", "Vertoningen"),
        "表示回数",
    ),
}

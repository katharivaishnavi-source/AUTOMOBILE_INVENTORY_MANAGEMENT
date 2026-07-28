from flask import Flask, render_template, request, jsonify
import uuid
import re
from threading import Lock
import bisect

app = Flask(__name__)

SHOWROOM_NAME = "Kia Signature Elite"
TOTAL_INITIAL_STOCK = 70

ledger_lock = Lock()

kia_images_pool = {
    "Kia Seltos": [
        "https://images.unsplash.com/photo-1541899481282-d53bffe3c35d?w=600&auto=format&fit=crop&q=80",
        "https://images.unsplash.com/photo-1502877338535-766e1452684a?w=600&auto=format&fit=crop&q=80"
    ],
    "Kia Sonet": [
        "https://images.unsplash.com/photo-1632245889029-e406faaa34cd?w=600&auto=format&fit=crop&q=80",
        "https://images.unsplash.com/photo-1549399542-7e3f8b79c341?w=600&auto=format&fit=crop&q=80"
    ],
    "Kia Carens": [
        "https://images.unsplash.com/photo-1619767886558-efdc259cde1a?w=600&auto=format&fit=crop&q=80"
    ],
    "Kia EV6": [
        "https://images.unsplash.com/photo-1616422285623-13ff0162193c?w=600&auto=format&fit=crop&q=80"
    ],
    "Kia Carnival": [
        "https://images.unsplash.com/photo-1503376780353-7e6692767b70?w=600&auto=format&fit=crop&q=80"
    ]
}

models_pool = [
    {"name": "Kia Seltos", "mileage": "16.8 kmpl", "engine": "1.5L CRDi VGT", "base_year": 2024},
    {"name": "Kia Sonet", "mileage": "18.2 kmpl", "engine": "1.0L Turbo GDi", "base_year": 2023},
    {"name": "Kia Carens", "mileage": "17.9 kmpl", "engine": "1.5L Smartstream", "base_year": 2025},
    {"name": "Kia EV6", "mileage": "528 km/charge", "engine": "Permanent Magnet Motor", "base_year": 2026},
    {"name": "Kia Carnival", "mileage": "14.1 kmpl", "engine": "2.2L CRDi", "base_year": 2024}
]

cars_inventory = {}

for i in range(1, TOTAL_INITIAL_STOCK + 1):
    model_info = models_pool[i % len(models_pool)]
    car_id = f"KIA-VIN-{1000 + i}"
    year = model_info["base_year"] if i > 15 else 2019
    
    if year >= 2024:
        price = 1500000 + (i * 12500)
    elif year >= 2021:
        price = 800000 + (i * 7500)
    else:
        price = 199100 - (i * 300)
        
    img_list = kia_images_pool[model_info["name"]]
    selected_img = img_list[i % len(img_list)]
    
    cars_inventory[car_id] = {
        "id": car_id,
        "name": model_info["name"],
        "mileage": model_info["mileage"],
        "engine": model_info["engine"],
        "year": year,
        "price": price,
        "image": selected_img,
        "status": "In Stock"
    }

sales_ledger = []

def binary_search_transaction(target_tx_id):
    low = 0
    high = len(sales_ledger) - 1
    while low <= high:
        mid = (low + high) // 2
        mid_tx_id = sales_ledger[mid]["transaction_id"]
        if mid_tx_id == target_tx_id:
            return sales_ledger[mid]
        elif mid_tx_id < target_tx_id:
            low = mid + 1
        else:
            high = mid - 1
    return None

def get_live_stock_count():
    return sum(1 for car in cars_inventory.values() if car["status"] == "In Stock")

def validate_bank_credentials(acc_num, ifsc_code, expected_ifsc_len=11):
    if not acc_num.isdigit() or not (8 <= len(acc_num) <= 18):
        return False, f"Account number must contain between 8 and 18 digits. Parsed length: {len(acc_num)}."
    
    ifsc_regex = r"^[A-Za-z0-9]{" + str(expected_ifsc_len) + r"}$"
    if not re.match(ifsc_regex, ifsc_code):
        return False, f"IFSC Routing layout token error. Must be exactly {expected_ifsc_len} alphanumeric characters."
    return True, ""

@app.route('/')
def home():
    return render_template('index.html', showroom_name=SHOWROOM_NAME)

@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html', showroom_name=SHOWROOM_NAME)

@app.route('/api/cars', methods=['GET'])
def get_cars():
    return jsonify({"cars": list(cars_inventory.values()), "remaining_stock": get_live_stock_count()})

@app.route('/api/purchase', methods=['POST'])
def purchase_car():
    data = request.json or {}
    car_id = data.get('car_id')
    customer_name = data.get('name', '').strip()
    customer_phone = data.get('phone', '').strip()
    country_code = data.get('country_code', '+91')
    payment_method = data.get('payment_method')
    
    if not customer_name:
        return jsonify({"success": False, "message": "Customer name field cannot be empty."}), 400

    if country_code not in ['+91', '+1', '+44', '+61', '+971']:
        return jsonify({"success": False, "message": "Unsupported country selection parameter route."}), 400

    if not customer_phone.isdigit() or len(customer_phone) != 10:
        return jsonify({"success": False, "message": "Phone number variant must be exactly 10 digits."}), 400

    with ledger_lock:
        if car_id in cars_inventory and cars_inventory[car_id]["status"] == "In Stock":
            car_unit = cars_inventory[car_id]
            payment_details = data.get('payment_details', {})
            
            # 1. Full Cash Routing
            if payment_method == "Full Cash / Down Payment Options":
                cash_route = payment_details.get('route_type')
                if not cash_route:
                    return jsonify({"success": False, "message": "Please select a valid cash/liquidity processing channel."}), 400
                    
            # 2. EMI Structural Routing
            elif payment_method == "Equated Monthly Installment (EMI Plan)":
                down_pay = float(payment_details.get('down_payment', 0) or 0)
                if down_pay >= car_unit["price"]:
                    return jsonify({"success": False, "message": "Down payment threshold must strictly be less than car valuation pricing."}), 400
                
                is_valid, err_msg = validate_bank_credentials(str(payment_details.get('acc', '')), str(payment_details.get('ifsc', '')), expected_ifsc_len=11)
                if not is_valid:
                    return jsonify({"success": False, "message": err_msg}), 400
                    
            # 3. Automated Loan Route
            elif payment_method == "Bank Automated Infrastructure Loan":
                selected_banks = payment_details.get('selected_banks', [])
                if not selected_banks or len(selected_banks) == 0:
                    return jsonify({"success": False, "message": "Underwriting configuration exception: At least one processing bank node must be chosen."}), 400
                
                is_valid, err_msg = validate_bank_credentials(str(payment_details.get('acc', '')), str(payment_details.get('ifsc', '')), expected_ifsc_len=11)
                if not is_valid:
                    return jsonify({"success": False, "message": err_msg}), 400
            else:
                return jsonify({"success": False, "message": "Unknown transaction payment selection classification framework token."}), 400

            cars_inventory[car_id]["status"] = "In Process"
            
            new_tx_id = str(uuid.uuid4())[:8].upper()
            transaction = {
                "transaction_id": new_tx_id,
                "car_id": car_id,
                "car_name": car_unit["name"],
                "price": car_unit["price"],
                "customer": customer_name,
                "phone": f"{country_code} {customer_phone}",
                "payment": payment_method,
                "stage": "In Process"
            }
            
            tx_keys = [t["transaction_id"] for t in sales_ledger]
            insert_pos = bisect.bisect_left(tx_keys, new_tx_id)
            sales_ledger.insert(insert_pos, transaction)
            
            return jsonify({"success": True, "message": "Booking finalized and locked in pipeline matrix!", "remaining_stock": get_live_stock_count()})
        
    return jsonify({"success": False, "message": "Vehicle is unavailable or already processed."}), 400

@app.route('/api/sales', methods=['GET', 'POST'])
def handle_sales():
    if request.method == 'POST':
        data = request.json or {}
        tx_id = data.get('transaction_id')
        action = data.get('action')
        
        with ledger_lock:
            tx = binary_search_transaction(tx_id)
            if tx:
                car_id = tx["car_id"]
                if action == "Confirm Sale":
                    tx["stage"] = "Sold"
                    cars_inventory[car_id]["status"] = "Sold"
                else:
                    tx["stage"] = "Cancelled"
                    cars_inventory[car_id]["status"] = "In Stock"
                return jsonify({"success": True})
            return jsonify({"success": False, "message": "Transaction workspace identification tracking reference key not found."}), 404
            
    return jsonify({"sales": sales_ledger, "remaining_stock": get_live_stock_count()})

if __name__ == '__main__':
    app.run(debug=True, port=5000)
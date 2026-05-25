import os
from werkzeug.utils import secure_filename
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session

app = Flask(__name__)
app.secret_key = "ruangrasa_secret_key"

UPLOAD_FOLDER = "static/uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

cart_data = {}
cart_restaurant = {"id": None}


def get_db_connection():
    conn = sqlite3.connect("ruangrasa.db")
    conn.row_factory = sqlite3.Row
    return conn


def save_image(file):
    if file and file.filename != "":
        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(file_path)
        return filename

    return None


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/contact")
def contact():
    return render_template("contact.html")


@app.route("/restaurants")
def restaurants():
    conn = get_db_connection()
    restaurants_data = conn.execute("SELECT * FROM restaurants").fetchall()
    conn.close()

    return render_template("restaurants.html", restaurants=restaurants_data)


@app.route("/restaurant/<int:restaurant_id>")
def restaurant_detail(restaurant_id):
    conn = get_db_connection()

    selected_restaurant = conn.execute(
        "SELECT * FROM restaurants WHERE id = ?", (restaurant_id,)
    ).fetchone()

    restaurant_menus = conn.execute(
        "SELECT * FROM menus WHERE restaurant_id = ?", (restaurant_id,)
    ).fetchall()

    conn.close()

    return render_template(
        "restaurant_detail.html",
        restaurant=selected_restaurant,
        menus=restaurant_menus,
    )


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if "user_id" not in session or session["role"] != "owner":
        return redirect(url_for("login"))

    owner_id = session["user_id"]
    conn = get_db_connection()

    owner_restaurant = conn.execute(
        "SELECT * FROM restaurants WHERE owner_id = ?",
        (owner_id,),
    ).fetchone()

    if request.method == "POST":
        form_type = request.form.get("form_type")

        if form_type == "restaurant":
            image_file = request.files.get("restaurant_image")
            image_name = save_image(image_file)

            conn.execute(
                """
                INSERT INTO restaurants (owner_id, name, category, address, open_hours, image)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    owner_id,
                    request.form.get("restaurant_name"),
                    request.form.get("category"),
                    request.form.get("address"),
                    request.form.get("open_hours"),
                    image_name,
                ),
            )

        elif form_type == "menu" and owner_restaurant:
            image_file = request.files.get("menu_image")
            image_name = save_image(image_file)

            conn.execute(
                """
                INSERT INTO menus (restaurant_id, name, price, description, category, image)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    owner_restaurant["id"],
                    request.form.get("menu_name"),
                    request.form.get("price"),
                    request.form.get("description"),
                    request.form.get("menu_category"),
                    image_name,
                ),
            )

        conn.commit()
        conn.close()

        return redirect(url_for("dashboard"))

    owner_restaurant = conn.execute(
        "SELECT * FROM restaurants WHERE owner_id = ?",
        (owner_id,),
    ).fetchone()

    menus_data = []
    orders_data = []

    pending_orders = 0
    completed_orders = 0
    total_revenue = 0

    if owner_restaurant:
        menus_data = conn.execute(
            "SELECT * FROM menus WHERE restaurant_id = ?",
            (owner_restaurant["id"],),
        ).fetchall()

        orders_rows = conn.execute(
            """
            SELECT
                orders.*,
                users.username AS customer_name,
                restaurants.name AS restaurant_name
            FROM orders
            JOIN restaurants ON orders.restaurant_id = restaurants.id
            JOIN users ON orders.customer_id = users.id
            WHERE restaurants.owner_id = ?
            ORDER BY orders.created_at DESC
            """,
            (owner_id,),
        ).fetchall()

        for order in orders_rows:
            items = conn.execute(
                """
                SELECT
                    order_items.quantity,
                    order_items.subtotal,
                    menus.name AS menu_name,
                    menus.price AS menu_price
                FROM order_items
                JOIN menus ON order_items.menu_id = menus.id
                WHERE order_items.order_id = ?
                """,
                (order["id"],),
            ).fetchall()

            orders_data.append(
                {
                    "id": order["id"],
                    "customer_name": order["customer_name"],
                    "restaurant_name": order["restaurant_name"],
                    "order_type": order["order_type"],
                    "total_price": order["total_price"],
                    "status": order["status"],
                    "created_at": order["created_at"],
                    "items": items,
                }
            )

        for order in orders_data:
            if order["status"] == "pending":
                pending_orders += 1

            if order["status"] == "completed":
                completed_orders += 1
                total_revenue += order["total_price"]

    conn.close()

    return render_template(
        "dashboard.html",
        restaurant=owner_restaurant,
        menus=menus_data,
        orders=orders_data,
        pending_orders=pending_orders,
        completed_orders=completed_orders,
        total_revenue=total_revenue,
    )


@app.route("/update-order-status/<int:order_id>/<status>")
def update_order_status(order_id, status):
    if "user_id" not in session or session.get("role") != "owner":
        return redirect(url_for("login"))

    conn = get_db_connection()

    order = conn.execute(
        """
        SELECT orders.*
        FROM orders
        JOIN restaurants ON orders.restaurant_id = restaurants.id
        WHERE orders.id = ? AND restaurants.owner_id = ?
        """,
        (order_id, session["user_id"]),
    ).fetchone()

    if order is None:
        conn.close()
        return "Akses ditolak."

    conn.execute(
        "UPDATE orders SET status = ? WHERE id = ?",
        (status, order_id),
    )

    conn.commit()
    conn.close()

    return redirect(url_for("dashboard") + "#orders-section")


@app.route("/delete-menu/<int:menu_id>")
def delete_menu(menu_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    menu = conn.execute(
        """
        SELECT menus.*
        FROM menus
        JOIN restaurants
        ON menus.restaurant_id = restaurants.id
        WHERE menus.id = ?
        AND restaurants.owner_id = ?
        """,
        (menu_id, session["user_id"]),
    ).fetchone()

    if menu is None:
        conn.close()
        return "Akses ditolak."

    conn.execute(
        "DELETE FROM menus WHERE id = ?",
        (menu_id,),
    )

    conn.commit()
    conn.close()

    return redirect(url_for("dashboard"))


@app.route("/edit-restaurant/<int:restaurant_id>", methods=["GET", "POST"])
def edit_restaurant(restaurant_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    restaurant = conn.execute(
        """
        SELECT * FROM restaurants
        WHERE id = ? AND owner_id = ?
        """,
        (restaurant_id, session["user_id"]),
    ).fetchone()

    if restaurant is None:
        conn.close()
        return "Akses ditolak."

    if request.method == "POST":
        conn.execute(
            """
            UPDATE restaurants
            SET name = ?, category = ?, address = ?, open_hours = ?
            WHERE id = ?
            """,
            (
                request.form.get("restaurant_name"),
                request.form.get("category"),
                request.form.get("address"),
                request.form.get("open_hours"),
                restaurant_id,
            ),
        )

        conn.commit()
        conn.close()

        return redirect(url_for("dashboard"))

    conn.close()

    return render_template(
        "edit_restaurant.html",
        restaurant=restaurant,
    )


@app.route("/delete-restaurant/<int:restaurant_id>")
def delete_restaurant(restaurant_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    restaurant = conn.execute(
        """
        SELECT * FROM restaurants
        WHERE id = ? AND owner_id = ?
        """,
        (restaurant_id, session["user_id"]),
    ).fetchone()

    if restaurant is None:
        conn.close()
        return "Akses ditolak."

    conn.execute(
        "DELETE FROM restaurants WHERE id = ?",
        (restaurant_id,),
    )

    conn.execute(
        "DELETE FROM menus WHERE restaurant_id = ?",
        (restaurant_id,),
    )

    conn.commit()
    conn.close()

    return redirect(url_for("dashboard"))


@app.route("/edit-menu/<int:menu_id>", methods=["GET", "POST"])
def edit_menu(menu_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    menu = conn.execute(
        """
        SELECT menus.*
        FROM menus
        JOIN restaurants
        ON menus.restaurant_id = restaurants.id
        WHERE menus.id = ?
        AND restaurants.owner_id = ?
        """,
        (menu_id, session["user_id"]),
    ).fetchone()

    if menu is None:
        conn.close()
        return "Akses ditolak."

    if request.method == "POST":
        conn.execute(
            """
            UPDATE menus
            SET name = ?, price = ?, category = ?, description = ?
            WHERE id = ?
            """,
            (
                request.form.get("menu_name"),
                request.form.get("price"),
                request.form.get("menu_category"),
                request.form.get("description"),
                menu_id,
            ),
        )

        conn.commit()
        conn.close()

        return redirect(url_for("dashboard"))

    conn.close()

    return render_template("edit_menu.html", menu=menu)


@app.route("/add-to-cart/<int:menu_id>")
def add_to_cart(menu_id):
    if "user_id" not in session:
        session["next_url"] = request.referrer
        return redirect(url_for("login"))

    if session.get("role") != "customer":
        return "Hanya customer yang bisa memesan."

    conn = get_db_connection()

    menu = conn.execute("SELECT * FROM menus WHERE id = ?", (menu_id,)).fetchone()

    conn.close()

    if menu:
        restaurant_id = menu["restaurant_id"]

        if cart_restaurant["id"] is None:
            cart_restaurant["id"] = restaurant_id

        elif cart_restaurant["id"] != restaurant_id:
            return "Cart hanya boleh berisi menu dari satu restaurant."

        if menu_id in cart_data:
            cart_data[menu_id]["quantity"] += 1
        else:
            cart_data[menu_id] = {
                "id": menu["id"],
                "restaurant_id": menu["restaurant_id"],
                "name": menu["name"],
                "price": int(menu["price"]),
                "description": menu["description"],
                "category": menu["category"],
                "image": menu["image"],
                "quantity": 1,
            }

    return redirect(url_for("cart"))


@app.route("/cart")
def cart():
    cart_items = list(cart_data.values())
    total_price = 0

    for item in cart_items:
        item["subtotal"] = item["price"] * item["quantity"]
        total_price += item["subtotal"]

    return render_template(
        "cart.html",
        cart_items=cart_items,
        total_price=total_price,
        restaurant_id=cart_restaurant["id"],
    )


@app.route("/remove-from-cart/<int:menu_id>")
def remove_from_cart(menu_id):
    if menu_id in cart_data:
        del cart_data[menu_id]

    return redirect(url_for("cart"))


@app.route("/increase-cart/<int:menu_id>")
def increase_cart(menu_id):
    if menu_id in cart_data:
        cart_data[menu_id]["quantity"] += 1

    return redirect(url_for("cart"))


@app.route("/decrease-cart/<int:menu_id>")
def decrease_cart(menu_id):
    if menu_id in cart_data:
        cart_data[menu_id]["quantity"] -= 1

        if cart_data[menu_id]["quantity"] <= 0:
            del cart_data[menu_id]

    return redirect(url_for("cart"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        email = request.form.get("email")
        password = request.form.get("password")
        role = request.form.get("role")

        conn = get_db_connection()

        conn.execute(
            """
            INSERT INTO users (username, email, password, role)
            VALUES (?, ?, ?, ?)
            """,
            (username, email, password, role),
        )

        conn.commit()
        conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        role = request.form.get("role")

        conn = get_db_connection()

        user = conn.execute(
            """
            SELECT * FROM users
            WHERE email = ? AND password = ? AND role = ?
            """,
            (email, password, role),
        ).fetchone()

        conn.close()

        if user:
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["email"] = user["email"]
            session["role"] = user["role"]

            next_url = session.pop("next_url", None)

            if next_url:
                return redirect(next_url)

            if user["role"] == "owner":
                return redirect(url_for("dashboard"))

            return redirect(url_for("restaurants"))

        return "Login gagal. Email, password, atau role salah."

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()

    cart_data.clear()
    cart_restaurant["id"] = None

    return redirect(url_for("login"))


@app.route("/checkout", methods=["POST"])
def checkout():
    if "user_id" not in session or session.get("role") != "customer":
        return redirect(url_for("login"))

    if not cart_data:
        return redirect(url_for("cart"))

    order_type = request.form.get("order_type")
    customer_id = session["user_id"]
    restaurant_id = cart_restaurant["id"]

    cart_items = list(cart_data.values())
    total_price = 0

    for item in cart_items:
        item["subtotal"] = item["price"] * item["quantity"]
        total_price += item["subtotal"]

    conn = get_db_connection()

    cursor = conn.execute(
        """
        INSERT INTO orders (customer_id, restaurant_id, order_type, total_price, status)
        VALUES (?, ?, ?, ?, ?)
        """,
        (customer_id, restaurant_id, order_type, total_price, "pending"),
    )

    order_id = cursor.lastrowid

    for item in cart_items:
        conn.execute(
            """
            INSERT INTO order_items (order_id, menu_id, quantity, subtotal)
            VALUES (?, ?, ?, ?)
            """,
            (order_id, item["id"], item["quantity"], item["subtotal"]),
        )

    conn.commit()
    conn.close()

    cart_data.clear()
    cart_restaurant["id"] = None

    return redirect(url_for("checkout_success", order_id=order_id))


@app.route("/checkout-success/<int:order_id>")
def checkout_success(order_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    order = conn.execute(
        """
        SELECT orders.*, restaurants.name AS restaurant_name
        FROM orders
        JOIN restaurants ON orders.restaurant_id = restaurants.id
        WHERE orders.id = ? AND orders.customer_id = ?
        """,
        (order_id, session["user_id"]),
    ).fetchone()

    if order is None:
        conn.close()
        return "Order tidak ditemukan."

    order_items = conn.execute(
        """
        SELECT 
            order_items.*, 
            menus.name AS menu_name, 
            menus.price AS menu_price,
            menus.image AS menu_image
        FROM order_items
        JOIN menus ON order_items.menu_id = menus.id
        WHERE order_items.order_id = ?
        """,
        (order_id,),
    ).fetchall()

    conn.close()

    return render_template(
        "checkout_success.html",
        order=order,
        order_items=order_items,
    )


@app.route("/my-orders")
def my_orders():
    if "user_id" not in session or session.get("role") != "customer":
        return redirect(url_for("login"))

    conn = get_db_connection()

    orders = conn.execute(
        """
        SELECT orders.*, restaurants.name AS restaurant_name
        FROM orders
        JOIN restaurants ON orders.restaurant_id = restaurants.id
        WHERE orders.customer_id = ?
        ORDER BY orders.created_at DESC
        """,
        (session["user_id"],),
    ).fetchall()

    conn.close()

    return render_template("my_orders.html", orders=orders)


if __name__ == "__main__":
    app.run(debug=True)

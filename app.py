import os
from datetime import datetime, date
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

# ---- Configuração base ----
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

def create_app():
    app = Flask(__name__, instance_relative_config=True)

    # Instância e pastas
    try:
        os.makedirs(app.instance_path, exist_ok=True)
    except OSError:
        pass

    # Configurações com variáveis de ambiente e defaults seguros para dev
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev"),
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", "sqlite:///app.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        UPLOAD_FOLDER=os.environ.get("UPLOAD_FOLDER", os.path.join("uploads", "contracts")),
        MAX_CONTENT_LENGTH=int(os.environ.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024)),  # 16MB
        ALLOWED_EXTENSIONS={"pdf", "docx", "png", "jpg", "jpeg"},
    )

    # Caminho absoluto da pasta de upload
    app.config["UPLOAD_FOLDER_ABS"] = os.path.join(BASE_DIR, app.config["UPLOAD_FOLDER"])
    os.makedirs(app.config["UPLOAD_FOLDER_ABS"], exist_ok=True)

    # Banco de dados
    db_path = app.config["SQLALCHEMY_DATABASE_URI"]
    if db_path.startswith("sqlite:///") and not os.path.isabs(db_path.replace("sqlite:///", "")):
        # Salva o banco dentro de instance/ se for relativo (sqlite:///app.db)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(app.instance_path, db_path.replace("sqlite:///", ""))

    return app

app = create_app()
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

# ---- Modelos ----
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Client(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(50))
    address = db.Column(db.String(200))
    notes = db.Column(db.Text)
    contract_filename = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    services = db.relationship("Service", backref="client", lazy=True, cascade="all, delete-orphan")

class Service(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    date = db.Column(db.Date, default=date.today, nullable=False)
    description = db.Column(db.String(255), nullable=False)
    value = db.Column(db.Float)
    status = db.Column(db.String(50), default="feito")

# ---- Login ----
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ---- Utils ----
def allowed_file(filename):
    if '.' in filename:
        ext = filename.rsplit('.', 1)[1].lower()
        return ext in app.config["ALLOWED_EXTENSIONS"]
    return False

# ---- CLI ----
@app.cli.command("init-db")
def init_db():
    """Cria as tabelas do banco de dados."""
    with app.app_context():
        db.create_all()
        print("Banco inicializado.")

@app.cli.command("create-admin")
def create_admin():
    """Cria um usuário administrador via terminal."""
    import click
    username = click.prompt("Usuário")
    if User.query.filter_by(username=username).first():
        click.echo("Usuário já existe.")
        return
    password = click.prompt("Senha", hide_input=True, confirmation_prompt=True)
    u = User(username=username)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    click.echo(f"Usuário '{username}' criado.")

# ---- Rotas ----
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            flash("Login realizado com sucesso.", "success")
            return redirect(url_for("dashboard"))
        flash("Credenciais inválidas.", "danger")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Você saiu do sistema.", "info")
    return redirect(url_for("login"))

@app.route("/")
@login_required
def dashboard():
    counts = {
        "clients": Client.query.count(),
        "services": Service.query.count(),
    }
    return render_template("dashboard.html", counts=counts)

@app.route("/clients")
@login_required
def clients_list():
    q = request.args.get("q", "").strip()
    query = Client.query
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(Client.name.ilike(like), Client.email.ilike(like)))
    clients = query.order_by(Client.created_at.desc()).all()
    return render_template("clients_list.html", clients=clients)

@app.route("/clients/new", methods=["GET", "POST"])
@login_required
def client_new():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip() or None
        phone = request.form.get("phone", "").strip() or None
        address = request.form.get("address", "").strip() or None
        notes = request.form.get("notes", "").strip() or None

        if not name:
            flash("Nome é obrigatório.", "danger")
            return render_template("clients_form.html", client=None)

        client = Client(name=name, email=email, phone=phone, address=address, notes=notes)

        # Upload de contrato
        file = request.files.get("contract")
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Extensão de arquivo não permitida.", "danger")
                return render_template("clients_form.html", client=None)
            filename = secure_filename(file.filename)
            # Prefixo com ID temporal para evitar colisões (substituído após salvar para ter ID real se necessário)
            saved_name = f"tmp_{datetime.utcnow().timestamp()}_{filename}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER_ABS"], saved_name)
            file.save(save_path)
            client.contract_filename = saved_name

        db.session.add(client)
        db.session.commit()

        flash("Cliente criado com sucesso.", "success")
        return redirect(url_for("client_detail", client_id=client.id))

    return render_template("clients_form.html", client=None)

@app.route("/clients/<int:client_id>/edit", methods=["GET", "POST"])
@login_required
def client_edit(client_id):
    client = Client.query.get_or_404(client_id)
    if request.method == "POST":
        client.name = request.form.get("name", "").strip() or client.name
        client.email = request.form.get("email", "").strip() or None
        client.phone = request.form.get("phone", "").strip() or None
        client.address = request.form.get("address", "").strip() or None
        client.notes = request.form.get("notes", "").strip() or None

        file = request.files.get("contract")
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Extensão de arquivo não permitida.", "danger")
                return render_template("clients_form.html", client=client)
            filename = secure_filename(file.filename)
            saved_name = f"client{client.id}_{datetime.utcnow().timestamp()}_{filename}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER_ABS"], saved_name)
            file.save(save_path)
            client.contract_filename = saved_name

        db.session.commit()
        flash("Cliente atualizado com sucesso.", "success")
        return redirect(url_for("client_detail", client_id=client.id))

    return render_template("clients_form.html", client=client)

@app.route("/clients/<int:client_id>")
@login_required
def client_detail(client_id):
    client = Client.query.get_or_404(client_id)
    return render_template("client_detail.html", client=client)

@app.route("/clients/<int:client_id>/contract")
@login_required
def download_contract(client_id):
    client = Client.query.get_or_404(client_id)
    if not client.contract_filename:
        abort(404)
    return send_from_directory(app.config["UPLOAD_FOLDER_ABS"], client.contract_filename, as_attachment=True)

@app.route("/services/new", methods=["GET", "POST"])
@login_required
def service_new():
    client_id = request.args.get("client_id", type=int) or request.form.get("client_id", type=int)
    if not client_id:
        flash("Cliente não informado.", "danger")
        return redirect(url_for("clients_list"))
    client = Client.query.get_or_404(client_id)

    if request.method == "POST":
        date_str = request.form.get("date")
        description = request.form.get("description", "").strip()
        value = request.form.get("value", type=float)
        status = request.form.get("status", "feito")

        if not description:
            flash("Descrição é obrigatória.", "danger")
            return render_template("service_form.html", client=client, default_date=datetime.today().strftime("%Y-%m-%d"))

        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else date.today()
        except Exception:
            dt = date.today()

        s = Service(client_id=client.id, date=dt, description=description, value=value, status=status)
        db.session.add(s)
        db.session.commit()
        flash("Serviço registrado com sucesso.", "success")
        return redirect(url_for("client_detail", client_id=client.id))

    default_date = datetime.today().strftime("%Y-%m-%d")
    return render_template("service_form.html", client=client, default_date=default_date)

# ---- Proteções simples ----
@app.errorhandler(413)
def too_large(e):
    flash("Arquivo muito grande. Limite atingido.", "danger")
    return redirect(request.referrer or url_for("clients_list"))

# Redireciona para login se não autenticado
@app.before_request
def require_login():
    if request.endpoint not in ("login", "static") and not current_user.is_authenticated:
        # Permite CLI e erros
        if request.endpoint and request.endpoint.startswith("static"):
            return
        if request.endpoint == None:
            return
        return redirect(url_for("login"))

if __name__ == "__main__":
    # Executar via: python app.py (opcional, recomenda-se 'flask run')
    with app.app_context():
        db.create_all()
    app.run(debug=True)
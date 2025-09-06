# CRM de Clientes (Flask)

Sistema web simples para cadastro de clientes, registro de serviços e upload de contratos.

## Funcionalidades
- Login/Logout (Flask-Login)
- Cadastrar clientes (nome, e-mail, telefone, endereço, observações)
- Upload de contrato do cliente (PDF, DOCX, PNG, JPG)
- Registrar serviços para cada cliente (data, descrição, valor, status)
- Busca de clientes por nome/e-mail
- Dashboard com contagem de clientes e serviços

## Requisitos
- Python 3.10+
- Pip

## Instalação
```bash
cd cliente_crm_flask
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Configuração
1. Copie `.env.example` para `.env` e edite os valores:
   - `SECRET_KEY` — defina uma chave secreta forte.
   - `DATABASE_URL` — ex.: `sqlite:///app.db` (ficará em `instance/app.db`).
   - `UPLOAD_FOLDER` — já aponta para `uploads/contracts` por padrão.

## Executar (desenvolvimento)
```bash
# Na primeira vez, crie as tabelas:
flask --app app.py init-db
# Crie seu usuário administrador:
flask --app app.py create-admin
# Rode o servidor:
flask --app app.py run --debug
```

- Acesse: http://127.0.0.1:5000
- Faça login com o usuário criado.

## Estrutura
```
cliente_crm_flask/
├── app.py
├── requirements.txt
├── .env.example
├── instance/
│   └── (banco SQLite e configurações locais)
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── dashboard.html
│   ├── clients_list.html
│   ├── clients_form.html
│   ├── client_detail.html
│   ├── service_form.html
├── static/
│   └── styles.css
└── uploads/
    └── contracts/   (pasta para contratos)
```

## Produção (resumo)
- Use um servidor WSGI (ex.: `gunicorn`) e um servidor web (Nginx).
- Troque SQLite por PostgreSQL/MySQL.
- Proteja a pasta `uploads` e valide melhor os uploads.
- Use HTTPS e variáveis de ambiente seguras.

## Licença
MIT
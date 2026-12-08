"""Entrada da API na Vercel.

A Vercel procura uma variável "app" (WSGI) neste arquivo. O vercel.json manda
todas as chamadas /api/... para cá, e o Flask recebe o caminho original.

Cuidado com o nome: backend/app.py é o MÓDULO "app", e dentro dele há a
VARIÁVEL "app" (o Flask). Aqui importamos o módulo com outro nome e só no fim
expomos a variável "app" que a Vercel usa.
"""

import importlib
import os
import sys

PASTA_BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")
sys.path.insert(0, os.path.abspath(PASTA_BACKEND))  # para achar app.py e banco.py

modulo_backend = importlib.import_module("app")  # backend/app.py
create_app = modulo_backend.create_app

# backend/app.py já cria o app ao ser importado (app = create_app()); reusamos esse,
# para não criar as tabelas duas vezes a cada início da função.
app = modulo_backend.app

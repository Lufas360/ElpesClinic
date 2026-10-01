from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

app = FastAPI(
    title="Elpes Clinic API",
    description="API Elpes Clinic",
    version="1.0.0"
)

# ==========================================
# Models
# ==========================================

class LeadCreate(BaseModel):
    nome: str
    telefone: str
    email: Optional[str] = None
    origem: str
    servico_interesse: Optional[str] = None

class MarcaçãoResponse(BaseModel):
    id: str
    titulo: str
    data_inicio: datetime
    data_fim: datetime
    estado: str

# ==========================================
# Endpoints
# ==========================================

@app.get("/")
def read_root():
    return {}

@app.post("/api/leads", status_code=201)
def criar_lead(lead: LeadCreate):
    # TODO (TEE-43): Guardar na base de dados PostgreSQL usando SQLAlchemy
    # Por agora, simulamos o sucesso da operação
    print(f"Nova lead recebida: {lead.nome} vindo de {lead.origem}")
    return {
        "status": "sucesso",
        "mensagem": "Contacto guardado com sucesso",
        "dados_recebidos": lead
    }

@app.get("/api/calendar", response_model=List[MarcaçãoResponse])
def listar_marcacoes():
    # TODO (TEE-43): Fazer a chamada real à API do Google Calendar
    # Por agora, devolvemos dados falsos para o frontend poder desenhar o ecrã
    marcacoes_mock = []
    return marcacoes_mock
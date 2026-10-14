from django.test import TestCase, Client
import json

class APIContratoTest(TestCase):
    def setUp(self):
        self.client = Client()

    def test_criar_lead_com_sucesso(self):
        dados = {"nome": "Maria Silva", "telefone": "912345678"}
        resposta = self.client.post('/api/leads', json.dumps(dados), content_type='application/json')
        self.assertEqual(resposta.status_code, 201)

    def test_criar_lead_sem_nome(self):
        dados = {"telefone": "912345678"}
        resposta = self.client.post('/api/leads', json.dumps(dados), content_type='application/json')
        self.assertEqual(resposta.status_code, 400)
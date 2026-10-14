from django.shortcuts import render

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import json

@csrf_exempt
def criar_lead(request):
    if request.method == 'POST':
        try:
            dados = json.loads(request.body)
            if not dados.get('nome'):
                return JsonResponse({"erro": "O campo nome é obrigatório"}, status=400)    
            print(f"Nova lead recebida: {dados.get('nome')}")
            return JsonResponse({"status": "sucesso", "mensagem": "Lead processada"}, status=201)  
        except json.JSONDecodeError:
            return JsonResponse({"erro": "Formato JSON inválido"}, status=400)
        except Exception as e:
            return JsonResponse({"erro": f"Erro interno: {str(e)}"}, status=500)
    return JsonResponse({"erro": "Método não permitido. Use um pedido POST."}, status=405)

def listar_marcacoes(request):
    if request.method == 'GET':
        return JsonResponse([], safe=False)

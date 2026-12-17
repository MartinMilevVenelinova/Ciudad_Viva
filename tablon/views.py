"""Consulta de las temáticas y de los hilos del barrio."""
from django.shortcuts import render
from django.views.decorators.http import require_GET

from . import repositorio


@require_GET
def inicio(request):
    return render(request, "inicio.html", {
        "temas": repositorio.tematicas(), "hilos": repositorio.listar(),
    })

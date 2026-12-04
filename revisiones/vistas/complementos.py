from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import Http404
from django.shortcuts import render, redirect
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from ..casos_uso.complementos import obtener_origen, leer_numeros, previsualizar_complemento, confirmar_complemento
from ..dominio.facturacion import FacturacionInvalida
from ..dominio.servicios import servicio_efectivo
from ..casos_uso.facturacion import _monto


class ComplementoForm(forms.Form):
    odts = forms.CharField(label="Números de ODT", max_length=1500,
        widget=forms.Textarea(attrs={"rows": 3, "class": "fact-input", "style": "width:100%;max-width:640px", "placeholder": "79454, 79455"}),
        help_text="Hasta 100 ODT separadas por comas, espacios o saltos de línea.")
    motivo = forms.CharField(label="Motivo del complemento", max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3, "class": "fact-input", "style": "width:100%;max-width:640px"}))
    requisicion = forms.CharField(label="Nueva requisición", max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "off", "class": "fact-input"}))

    def clean_odts(self):
        valor = self.cleaned_data["odts"]
        try:
            leer_numeros(valor)
        except FacturacionInvalida as error:
            raise forms.ValidationError(str(error)) from None
        return valor


@login_required
@permission_required("revisiones.exportar_pagos_sstt", raise_exception=True)
@require_http_methods(["GET", "POST"])
def facturacion_complementaria(request, facturacion_id):
    try:
        origen = obtener_origen(request.user, facturacion_id)
    except FacturacionInvalida as error:
        raise Http404(str(error)) from None
    form = ComplementoForm(request.POST if request.method == "POST" else None)
    vista, filas = None, []
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        try:
            if request.POST.get("accion") == "confirmar":
                complemento = confirmar_complemento(request.user, origen.pk, datos["odts"],
                    datos["motivo"], datos["requisicion"], request.POST.get("confirmacion", ""))
                messages.success(request, "Complemento registrado con una nueva requisición. Las ODT ya no podrán facturarse en otro período.")
                return redirect(reverse("detalle_facturacion", args=[complemento.pk]))
            elif request.POST.get("accion") == "previsualizar":
                vista = previsualizar_complemento(request.user, origen.pk, datos["odts"], datos["motivo"], datos["requisicion"])
                filas = [{"odt": o, "servicio": servicio_efectivo(o.servicio, o.servicio_editado), "monto": _monto(o)} for o in vista.odts]
            else:
                raise FacturacionInvalida("Acción inválida. Previsualiza antes de confirmar.")
        except FacturacionInvalida as error:
            form.add_error(None, str(error))
    return render(request, "revisiones/facturacion_complementaria.html", {
        "form": form, "origen": origen, "facturacion": origen, "vista": vista, "filas": filas,
    })

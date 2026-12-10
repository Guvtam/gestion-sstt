const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const codigo = fs.readFileSync(process.argv[2], 'utf8');
function pagina(almacen, search, opciones = {}) {
    let submit, load, scroll;
    const tabla = {scrollLeft: 160};
    const window = {location:{pathname:'/cuentas/',search},scrollY:740,
        addEventListener:(evento, fn)=>{if(evento==='load')load=fn;},
        scrollTo:(x,y)=>{scroll=[x,y];}};
    const sessionStorage = {
        getItem:k=>almacen[k], setItem:(k,v)=>{almacen[k]=v;}, removeItem:k=>{delete almacen[k];}
    };
    if(opciones.bloqueado)sessionStorage.getItem=sessionStorage.setItem=()=>{throw Error('Bloqueado');};
    vm.runInNewContext(codigo,{window,sessionStorage,URLSearchParams,Date,Number,JSON,document:{
        querySelector:()=>tabla,querySelectorAll:()=>[{addEventListener:(_,fn)=>{submit=fn;}}]
    }});
    return {guardar:()=>submit(),cargar:()=>load(),tabla,resultado:()=>scroll};
}
const datos={};
pagina(datos,'?page=3&q=Cuenta%20DB&tipo=B2B&estado_ceco=sin&pendientes=1').guardar();
const despues=pagina(datos,'?q=Cuenta+DB&tipo=B2B&pendientes=1&estado_ceco=sin&page=3');
despues.cargar();assert.deepStrictEqual(despues.resultado(),[0,740]);assert.equal(despues.tabla.scrollLeft,160);
assert.deepStrictEqual(datos,{});
pagina(datos,'?q=Otra&page=3').guardar();
const distinta=pagina(datos,'?q=Otra&page=4');distinta.cargar();assert.equal(distinta.resultado(),undefined);
const vencido={'sstt.cuentas.ubicacion':JSON.stringify({url:'/cuentas/?q=X',y:700,x:100,fecha:Date.now()-120000})};
const vieja=pagina(vencido,'?q=X');vieja.cargar();assert.equal(vieja.resultado(),undefined);
const bloqueada=pagina({},'?q=X',{bloqueado:true});bloqueada.guardar();bloqueada.cargar();
console.log('OK: posición vertical/horizontal, orden de filtros, página distinta y almacenamiento bloqueado.');

// Leitor de 3MF colorido (Orca / Bambu / Snapmaker Orca). Sem DOM: roda na página, num Web Worker e no Node (testes).
//
// Lê as cores dos filamentos (Metadata/project_settings.config), a extrusora de cada objeto (Metadata/model_settings.config),
// as peças e matrizes (3D/3dmodel.model) e a malha de cada objeto (3D/Objects/*.model), inclusive o `paint_color` por triângulo.
// Devolve UMA geometria (posições + índices ordenados por filamento) com `grupos`, para um material por filamento.
//
//   const r = await lerColorido(uint8Array3mf, {progresso: (feito, total, texto) => …, cancelado: () => false});
//
// Estado de um triângulo: 1..N = filamento (extrusora) N; sem pintura vale a extrusora do objeto.
import {unzipSync, strFromU8} from './vendor/three/examples/jsm/libs/fflate.module.js';

// ---- paint_color --------------------------------------------------------------------------------------------------------
// "4" = filamento 1, "8" = 2, "xC" = 3 + x (hex): o último nibble é o código do nó; o estado "3" (bits 11) significa que o
// número vem no nibble seguinte, somado a 3. Valores longos são a árvore de um triângulo dividido: cada nó = 2 bits de
// lados divididos (0 = folha) + 2 bits (lado especial, ou o estado da folha); a string é lida do FIM para o começo.
// Na v1 vale o estado da primeira folha (os dados reais têm ~0,03% de triângulos divididos).
export function decodificarPaint(s) {
  if (!s) return 0;
  let i = s.length - 1;
  const nib = () => { if (i < 0) return -1; const v = parseInt(s[i--], 16); return Number.isNaN(v) ? -1 : v; };
  for (let guarda = 0; guarda < 64; guarda++) {            // desce pelo primeiro filho até achar uma folha
    const c = nib();
    if (c < 0) return 0;
    if ((c & 3) === 0) {
      const est = c >> 2;
      if (est < 3) return est;                              // 0 = sem pintura (usa a extrusora do objeto), 1 e 2 = filamentos 1 e 2
      const x = nib();
      return x < 0 ? 0 : x + 3;
    }
  }
  return 0;
}

// ---- varredura rápida do XML de malha (sem DOMParser, sem criar 2,6 milhões de objetos) ----------------------------------
const B = {lt: 60, gt: 62, sp: 32, eq: 61, q: 34, minus: 45, plus: 43, dot: 46, e: 101, E: 69, zero: 48, nove: 57, v: 118, t: 116, x: 120, y: 121, z: 122, slash: 47};

function numero(b, i, fim) {   // float/int em ASCII a partir de i; devolve [valor, próximo]
  let neg = false, v = 0, c = b[i];
  if (c === B.minus) { neg = true; c = b[++i]; } else if (c === B.plus) c = b[++i];
  while (c >= B.zero && c <= B.nove) { v = v * 10 + (c - B.zero); c = b[++i]; }
  if (c === B.dot) { let f = 0.1; c = b[++i]; while (c >= B.zero && c <= B.nove) { v += (c - B.zero) * f; f /= 10; c = b[++i]; } }
  if (c === B.e || c === B.E) {
    c = b[++i]; let en = 1, ev = 0;
    if (c === B.minus) { en = -1; c = b[++i]; } else if (c === B.plus) c = b[++i];
    while (c >= B.zero && c <= B.nove) { ev = ev * 10 + (c - B.zero); c = b[++i]; }
    v *= Math.pow(10, en * ev);
  }
  return [neg ? -v : v, i];
}

// Lê <vertex x= y= z=/> e <triangle v1= v2= v3= [paint_color="…"]/> de UM arquivo .model (um <mesh>, ou vários objetos).
// Devolve {objetos: Map(id -> {v: Float32Array, t: Uint32Array, p: Uint8Array})}.
export function lerMalhas(b) {
  const objetos = new Map();
  let id = null, vs = null, nv = 0, ts = null, nt = 0, ps = null;
  const fecha = () => { if (id !== null && vs) objetos.set(id, {v: vs.slice(0, nv * 3), t: ts ? ts.slice(0, nt * 3) : new Uint32Array(0), p: ps ? ps.slice(0, nt) : new Uint8Array(0)}); vs = ts = ps = null; nv = nt = 0; };
  const cresceF = (a, n) => { const r = new Float32Array(Math.max(n, a.length * 2)); r.set(a); return r; };
  const cresceU = (a, n) => { const r = new Uint32Array(Math.max(n, a.length * 2)); r.set(a); return r; };
  const cresceB = (a, n) => { const r = new Uint8Array(Math.max(n, a.length * 2)); r.set(a); return r; };
  const n = b.length;
  for (let i = 0; i < n; i++) {
    if (b[i] !== B.lt) continue;
    const c1 = b[i + 1];
    if (c1 === B.v && b[i + 2] === 101 && b[i + 3] === 114 && b[i + 4] === 116 && b[i + 5] === 101 && b[i + 6] === 120 && b[i + 7] === B.sp) {   // <vertex
      let j = i + 8, x = 0, y = 0, z = 0;
      while (j < n && b[j] !== B.gt) {
        const k = b[j];
        if ((k === B.x || k === B.y || k === B.z) && b[j + 1] === B.eq && b[j + 2] === B.q) {
          const r = numero(b, j + 3, n);
          if (k === B.x) x = r[0]; else if (k === B.y) y = r[0]; else z = r[0];
          j = r[1];
        } else j++;
      }
      if (!vs) vs = new Float32Array(3 * 4096);
      if (nv * 3 + 3 > vs.length) vs = cresceF(vs, nv * 3 + 3);
      vs[nv * 3] = x; vs[nv * 3 + 1] = y; vs[nv * 3 + 2] = z; nv++;
      i = j;
    } else if (c1 === B.t && b[i + 2] === 114 && b[i + 3] === 105 && b[i + 4] === 97 && b[i + 5] === 110 && b[i + 6] === 103 && b[i + 7] === 108 && b[i + 8] === 101 && b[i + 9] === B.sp) {   // <triangle
      let j = i + 10, v1 = 0, v2 = 0, v3 = 0, paint = 0;
      while (j < n && b[j] !== B.gt) {
        const k = b[j];
        if (k === B.v && b[j + 2] === B.eq && b[j + 3] === B.q) {
          const r = numero(b, j + 4, n); const w = b[j + 1];
          if (w === 49) v1 = r[0]; else if (w === 50) v2 = r[0]; else if (w === 51) v3 = r[0];
          j = r[1];
        } else if (k === 112 && b[j + 1] === 97 && b[j + 2] === 105 && b[j + 3] === 110 && b[j + 4] === 116 && b[j + 5] === 95 && b[j + 6] === 99 && b[j + 7] === 111 && b[j + 8] === 108 && b[j + 9] === 111 && b[j + 10] === 114 && b[j + 11] === B.eq && b[j + 12] === B.q) {
          let e = j + 13; while (e < n && b[e] !== B.q) e++;
          let s = ''; for (let q = j + 13; q < e; q++) s += String.fromCharCode(b[q]);
          paint = decodificarPaint(s); j = e + 1;
        } else j++;
      }
      if (!ts) { ts = new Uint32Array(3 * 4096); ps = new Uint8Array(4096); }
      if (nt * 3 + 3 > ts.length) { ts = cresceU(ts, nt * 3 + 3); ps = cresceB(ps, nt + 1); }
      ts[nt * 3] = v1; ts[nt * 3 + 1] = v2; ts[nt * 3 + 2] = v3; ps[nt] = paint > 255 ? 0 : paint; nt++;
      i = j;
    } else if (c1 === 111 && b[i + 2] === 98 && b[i + 3] === 106 && b[i + 4] === 101 && b[i + 5] === 99 && b[i + 6] === 116 && b[i + 7] === B.sp) {   // <object id="N"
      fecha();
      let j = i + 8;
      while (j < n && b[j] !== B.gt) {
        if (b[j] === 105 && b[j + 1] === 100 && b[j + 2] === B.eq && b[j + 3] === B.q && (b[j - 1] === B.sp)) { id = numero(b, j + 4, n)[0]; break; }
        j++;
      }
    }
  }
  fecha();
  return {objetos};
}

// ---- pequenos XML de configuração (tamanho de KB: texto + regex bastam) -------------------------------------------------
const attr = (tag, nome) => { const m = new RegExp(`(?:^|\\s)${nome}="([^"]*)"`).exec(tag); return m ? m[1] : null; };
const desescapa = s => String(s).replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');

export function lerProjeto(texto) {   // Metadata/project_settings.config (JSON)
  let j; try { j = JSON.parse(texto); } catch { return null; }
  const lista = k => (Array.isArray(j[k]) ? j[k].map(String) : []);
  const cores = lista('filament_colour').map(c => (/^#[0-9a-f]{6}/i.test(c) ? c.slice(0, 7).toUpperCase() : null));
  if (!cores.length || cores.every(c => !c)) return null;
  return {cores, nomes: lista('filament_settings_id'), tipos: lista('filament_type')};
}

export function lerConfigModelo(texto) {   // Metadata/model_settings.config -> {objetos: Map(id -> {nome, extrusora, partes: Map(id -> extrusora)}), placas: [{n, nome, objetos: [id]}]}
  const objetos = new Map(), placas = [];
  const re = /<object\s+id="(\d+)"[^>]*>([\s\S]*?)<\/object>/g; let m;
  while ((m = re.exec(texto))) {
    const corpo = m[2], partes = new Map();
    const semPartes = corpo.replace(/<part\s+id="(\d+)"[^>]*>([\s\S]*?)<\/part>/g, (_, pid, pc) => { const e = /key="extruder"\s+value="(\d+)"/.exec(pc); if (e) partes.set(+pid, +e[1]); return ''; });
    const ex = /key="extruder"\s+value="(\d+)"/.exec(semPartes), nome = /key="name"\s+value="([^"]*)"/.exec(semPartes);
    objetos.set(+m[1], {nome: nome ? desescapa(nome[1]) : '', extrusora: ex ? +ex[1] : 1, partes});
  }
  const rp = /<plate>([\s\S]*?)<\/plate>/g;
  while ((m = rp.exec(texto))) {
    const id = /key="plater_id"\s+value="(\d+)"/.exec(m[1]), nome = /key="plater_name"\s+value="([^"]*)"/.exec(m[1]);
    const objs = [...m[1].matchAll(/key="object_id"\s+value="(\d+)"/g)].map(x => +x[1]);
    placas.push({n: id ? +id[1] : placas.length + 1, nome: nome ? desescapa(nome[1]) : '', objetos: objs});
  }
  return {objetos, placas};
}

export const ARQ_PRINCIPAL = '3D/3dmodel.model';
const matriz = s => { const a = String(s || '').trim().split(/\s+/).map(Number); return a.length === 12 && a.every(Number.isFinite) ? a : [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]; };

// Tira os blocos <mesh>…</mesh> de um .model (deixa <mesh/>) para decodificar só a estrutura: o 3dmodel.model de alguns 3MF tem
// centenas de MB porque a malha está dentro dele. Opera sobre bytes; devolve texto.
export function estruturaSemMalhas(b) {
  const ini = [60, 109, 101, 115, 104, 62], fim = [60, 47, 109, 101, 115, 104, 62];   // "<mesh>" e "</mesh>"
  const acha = (alvo, de) => { const n = alvo.length, a0 = alvo[0]; for (let i = de, m = b.length - n; i <= m; i++) { if (b[i] !== a0) continue; let k = 1; while (k < n && b[i + k] === alvo[k]) k++; if (k === n) return i; } return -1; };
  const partes = []; let pos = 0;
  for (;;) {
    const i = acha(ini, pos);
    if (i < 0) break;
    const j = acha(fim, i + ini.length);
    if (j < 0) break;
    partes.push(b.subarray(pos, i), new TextEncoder().encode('<mesh/>'));
    pos = j + fim.length;
  }
  if (!partes.length) return strFromU8(b);
  partes.push(b.subarray(pos));
  return strFromU8(partes.length === 1 ? partes[0] : concat(partes));
}
const concat = ps => { const r = new Uint8Array(ps.reduce((n, p) => n + p.length, 0)); let o = 0; for (const p of ps) { r.set(p, o); o += p.length; } return r; };

export function lerEstrutura(texto) {   // 3D/3dmodel.model -> {objetos: Map(id -> [{caminho, objeto, m}]), itens: [{objeto, m}]}
  const objetos = new Map(), itens = [];
  const ro = /<object\s+([^>]*)>([\s\S]*?)<\/object>/g; let m;
  while ((m = ro.exec(texto))) {
    const id = attr(m[1], 'id'); if (id === null) continue;
    const comps = [...m[2].matchAll(/<component\s+([^>]*?)\/?>/g)].map(c => ({caminho: (attr(c[1], 'p:path') || '').replace(/^\//, '') || ARQ_PRINCIPAL, objeto: +attr(c[1], 'objectid'), m: matriz(attr(c[1], 'transform'))}));
    if (!comps.length && /<mesh\b/.test(m[2])) comps.push({caminho: ARQ_PRINCIPAL, objeto: +id, m: [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]});   // malha dentro do próprio objeto
    objetos.set(+id, comps);
  }
  const rb = /<build[\s\S]*?<\/build>/.exec(texto);
  if (rb) for (const it of rb[0].matchAll(/<item\s+([^>]*?)\/?>/g)) itens.push({objeto: +attr(it[1], 'objectid'), m: matriz(attr(it[1], 'transform')), imprimivel: attr(it[1], 'printable') !== '0'});
  return {objetos, itens};
}

// 3MF: ponto linha (x y z 1) × matriz 4×3 (m00 m01 m02 m10 m11 m12 m20 m21 m22 tx ty tz)
const aplica = (m, x, y, z) => [x * m[0] + y * m[3] + z * m[6] + m[9], x * m[1] + y * m[4] + z * m[7] + m[10], x * m[2] + y * m[5] + z * m[8] + m[11]];
export function compor(a, b) {   // primeiro a, depois b
  const r = new Array(12);
  for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) r[i * 3 + j] = a[i * 3] * b[j] + a[i * 3 + 1] * b[3 + j] + a[i * 3 + 2] * b[6 + j];
  for (let j = 0; j < 3; j++) r[9 + j] = a[9] * b[j] + a[10] * b[3 + j] + a[11] * b[6 + j] + b[9 + j];
  return r;
}

export class Cancelado extends Error {}

// ---- leitura completa ---------------------------------------------------------------------------------------------------
export async function lerColorido(u8, {progresso = () => {}, cancelado = () => false, soPlaca = null} = {}) {
  const arq = nome => { const r = unzipSync(u8, {filter: f => f.name === nome}); return r[nome] || null; };
  const texto = nome => { const b = arq(nome); return b ? strFromU8(b) : null; };
  const proj = texto('Metadata/project_settings.config');
  const projeto = proj && lerProjeto(proj);
  if (!projeto) throw new Error('este arquivo não traz as cores dos filamentos');
  const cfg = lerConfigModelo(texto('Metadata/model_settings.config') || '') ;
  const bModelo = arq(ARQ_PRINCIPAL); if (!bModelo) throw new Error('3MF sem 3D/3dmodel.model');
  const est = lerEstrutura(estruturaSemMalhas(bModelo));
  // soPlaca: número da placa, 'primeira' (a primeira do projeto; sem placas no arquivo, lê tudo) ou nada (tudo)
  const placaAlvo = soPlaca === 'primeira' ? cfg.placas[0] || null : soPlaca ? cfg.placas.find(p => p.n === soPlaca) || {objetos: []} : null;
  const noPlaca = placaAlvo ? new Set(placaAlvo.objetos) : null;

  const itens = est.itens.filter(i => i.imprimivel !== false && (!noPlaca || noPlaca.has(i.objeto)));
  // arquivos de malha precisos, na ordem de uso (cada um é lido uma vez)
  const caminhos = [...new Set(itens.flatMap(i => (est.objetos.get(i.objeto) || []).map(c => c.caminho)).filter(Boolean))];
  let pos = new Float32Array(3 * 65536), nPos = 0, tri = new Uint32Array(3 * 65536), est8 = new Uint8Array(65536), nTri = 0;
  const cabe = (v, t) => {
    if ((nPos + v) * 3 > pos.length) { const n = new Float32Array(Math.max((nPos + v) * 3, pos.length * 2)); n.set(pos); pos = n; }
    if ((nTri + t) * 3 > tri.length) { const n = new Uint32Array(Math.max((nTri + t) * 3, tri.length * 2)); n.set(tri); tri = n; const e = new Uint8Array(Math.max(nTri + t, est8.length * 2)); e.set(est8); est8 = e; }
  };
  let feitos = 0;
  for (const caminho of caminhos) {
    if (cancelado()) throw new Cancelado('cancelado');
    progresso(feitos, caminhos.length, `lendo objetos ${feitos + 1}/${caminhos.length}…`);
    await new Promise(r => setTimeout(r, 0));                // deixa a fila de mensagens (Cancelar) respirar entre os arquivos
    const bytes = arq(caminho); if (!bytes) { feitos++; continue; }
    const {objetos: mal} = lerMalhas(bytes);
    for (const it of itens) for (const c of est.objetos.get(it.objeto) || []) {
      if (c.caminho !== caminho) continue;
      const malha = mal.get(c.objeto); if (!malha) continue;
      const cfgObj = cfg.objetos.get(it.objeto), extr = (cfgObj && (cfgObj.partes.get(c.objeto) || cfgObj.extrusora)) || 1;
      const M = compor(c.m, it.m), nv = malha.v.length / 3, nt = malha.p.length;
      cabe(nv, nt);
      for (let k = 0; k < nv; k++) { const p = aplica(M, malha.v[k * 3], malha.v[k * 3 + 1], malha.v[k * 3 + 2]); const o = (nPos + k) * 3; pos[o] = p[0]; pos[o + 1] = p[1]; pos[o + 2] = p[2]; }
      const base = nPos;
      for (let k = 0; k < nt; k++) {
        const o = (nTri + k) * 3;
        tri[o] = malha.t[k * 3] + base; tri[o + 1] = malha.t[k * 3 + 1] + base; tri[o + 2] = malha.t[k * 3 + 2] + base;
        est8[nTri + k] = malha.p[k] || extr;
      }
      nPos += nv; nTri += nt;
    }
    feitos++;
  }
  progresso(caminhos.length, caminhos.length, 'montando as cores…');
  // ordena os índices por filamento (ordenação por contagem) e cria um grupo por filamento
  let nFil = projeto.cores.length; for (let k = 0; k < nTri; k++) if (est8[k] > nFil) nFil = est8[k];
  const cont = new Uint32Array(nFil + 2);
  for (let k = 0; k < nTri; k++) cont[est8[k]]++;
  const ini = new Uint32Array(nFil + 2); for (let f = 1; f <= nFil + 1; f++) ini[f] = ini[f - 1] + cont[f - 1];
  const usado = ini.slice(), indices = new Uint32Array(nTri * 3);
  for (let k = 0; k < nTri; k++) { const d = usado[est8[k]]++ * 3; indices[d] = tri[k * 3]; indices[d + 1] = tri[k * 3 + 1]; indices[d + 2] = tri[k * 3 + 2]; }
  const filamentos = [], grupos = [];
  for (let f = 0; f <= nFil; f++) {
    if (!cont[f]) continue;
    grupos.push({filamento: f, inicio: ini[f] * 3, contagem: cont[f] * 3});
    filamentos.push({n: f, cor: f >= 1 ? projeto.cores[f - 1] || '#B0B0B0' : '#B0B0B0', nome: projeto.nomes[f - 1] || '', tipo: projeto.tipos[f - 1] || '', triangulos: cont[f]});
  }
  const posicoes = pos.slice(0, nPos * 3);
  const caixa = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
  for (let k = 0; k < nPos; k++) for (let a = 0; a < 3; a++) { const v = posicoes[k * 3 + a]; if (v < caixa[a]) caixa[a] = v; if (v > caixa[a + 3]) caixa[a + 3] = v; }
  return {posicoes, indices, grupos, filamentos, placas: cfg.placas, triangulos: nTri, vertices: nPos, caixa};
}
// FIM-LEITOR3MF

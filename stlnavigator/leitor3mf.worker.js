// Worker do 3D Colorido: lê o 3MF fora da página (a janela segue utilizável). Cancelar = o dono chama worker.terminate().
//   página -> worker: {buf: ArrayBuffer, soPlaca?: número}      worker -> página: {prog: {a, b, t}} … depois {ok: resultado} ou {erro: texto}
import {lerColorido} from './leitor3mf.js';

self.onmessage = async e => {
  const {buf, soPlaca = null} = e.data || {};
  try {
    const r = await lerColorido(new Uint8Array(buf), {soPlaca, progresso: (a, b, t) => self.postMessage({prog: {a, b, t}})});
    self.postMessage({ok: r}, [r.posicoes.buffer, r.indices.buffer]);
  } catch (err) {
    self.postMessage({erro: String((err && err.message) || err)});
  }
};

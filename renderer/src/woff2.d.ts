// O empacotador do Remotion transforma o import de um .woff2 no endereço do arquivo.
declare module "*.woff2" {
  const url: string;
  export default url;
}

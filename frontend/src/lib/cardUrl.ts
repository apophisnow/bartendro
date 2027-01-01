export function cardUrl(src: string) {
  return src.replace(
    /^\/static\/images\/(drinks|ingredients)\/(\d+_(?:light|dark))\.(?:jpe?g|png|webp)(\?.*)?$/,
    "/static/images/cards/$1/$2.webp$3"
  );
}

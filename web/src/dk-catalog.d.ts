declare module "praxis-dk-words" {
  const words: (string | { word: string; pages?: number[]; category?: string; categories?: string[] })[];
  export default words;
}

/** @type {import('next').NextConfig} */
// output: "standalone" produit un serveur autonome (.next/standalone) : image Docker légère (Dockerfile.frontend).
const nextConfig = { reactStrictMode: true, output: "standalone" };
export default nextConfig;

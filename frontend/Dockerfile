# Etap 1: zbudowanie wersji produkcyjnej (vite build -> pliki statyczne w /app/dist)
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Vite wstawia adres API do kodu podczas budowania, więc podaje się go jako argument obrazu
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# Etap 2: serwowanie plików statycznych przez nginx (bez Node.js w obrazie końcowym)
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80

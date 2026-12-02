# syntax=docker/dockerfile:1

FROM node:24-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
ARG VITE_AUTH_LOGIN
ARG VITE_AUTH_PASSWORD
ARG API_URL=
ENV VITE_AUTH_LOGIN=$VITE_AUTH_LOGIN
ENV VITE_AUTH_PASSWORD=$VITE_AUTH_PASSWORD
ENV API_URL=$API_URL
RUN npm run build

FROM nginx:1.28-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

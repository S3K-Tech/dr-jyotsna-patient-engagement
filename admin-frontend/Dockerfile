FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Accept VITE_API_URL as a build argument so Vite bakes it into the bundle.
# Pass this when building the image:
#   docker build --build-arg VITE_API_URL=https://backend-production-c2bc6.up.railway.app .
ARG VITE_API_URL
ENV VITE_API_URL=$VITE_API_URL

RUN npm run build

EXPOSE 3000

CMD ["npm", "start"]

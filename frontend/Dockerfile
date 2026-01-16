FROM node:18-alpine
WORKDIR /app
COPY package.json /app/
COPY package-lock.json /app/  
RUN npm install --silent
COPY . /app
EXPOSE 3000
CMD ["npm", "start"]

// Выполняется mongosh при первом старте контейнера (пустой том).
// app_lab — приложение (чтение/запись только в учебные БД), ro_lab — только чтение.
const appPwd = process.env.MONGO_APP_PASSWORD;
const roPwd = process.env.MONGO_RO_PASSWORD;
const lib = db.getSiblingDB("lab15_library");

lib.createUser({
  user: "app_lab", pwd: appPwd,
  roles: [
    { role: "readWrite", db: "lab15_library" },
    { role: "readWrite", db: "lab15_library_test" },
  ],
});
lib.createUser({
  user: "ro_lab", pwd: roPwd,
  roles: [{ role: "read", db: "lab15_library" }],
});

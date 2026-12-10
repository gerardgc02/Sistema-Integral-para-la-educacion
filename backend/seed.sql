-- =========================================================================
-- DATOS INICIALES DEL SISTEMA (seed.sql)
-- =========================================================================

-- 1. Insertar Roles del Sistema
INSERT INTO roles (id, name, description) VALUES
(1, 'alumno', 'Acceso a expediente, calificaciones y horarios personales'),
(2, 'maestro', 'Acceso a captura de calificaciones y grupos asignados'),
(3, 'control', 'Gestión académica y trámites escolares'),
(4, 'soporte', 'Administración técnica y auditoría del sistema'),
(5, 'direccion', 'Supervisión académica, alertas y comunicados');

-- 2. Insertar Usuarios Base (Contraseñas en texto plano para prototipo local)
INSERT INTO users (id, username, password_hash, full_name, role_id) VALUES
(1, 'Alumno1', '1111', 'Carlos Méndez', 1),
(2, 'Maestro1', '2222', 'Ana Torres', 2),
(3, 'super1', '3333', 'Roberto Silva', 3),
(4, 'FranciscoJimenez', '4444', 'Francisco Jiménez', 4),
(5, 'Maestro2', '5555', 'Docente de Prueba Dos', 2),
(6, 'Maestro3', '6666', 'Docente de Prueba Tres', 2),
(7, 'Alumno2', '7777', 'Estudiante de Prueba Dos', 1),
(8, 'Alumno3', '8888', 'Estudiante de Prueba Tres', 1),
(9, 'direccion1', 'Direccion2026!', 'Directivo de Prueba', 5),
(10, 'control2', 'Control2026!', 'Control Escolar de Prueba Dos', 3),
(11, 'control3', 'Control2026#', 'Control Escolar de Prueba Tres', 3),
(12, 'soporte2', 'Soporte2026!', 'Soporte de Prueba Dos', 4),
(13, 'soporte3', 'Soporte2026#', 'Soporte de Prueba Tres', 4),
(14,'GerardoGuzman','SuperAdmin','Administrador principal',4),
(15,'BrendaBeatriz','SuperAdmin','Administrador principal',4);

-- 3. Datos generales de contacto. Los dominios .invalid son solo de ejemplo.
INSERT INTO user_profiles (user_id, contact_email) VALUES
(1, 'alumno1@example.invalid'),
(2, 'maestro1@example.invalid'),
(3, 'control@example.invalid'),
(4, 'soporte@example.invalid'),
(5, 'maestro2@example.invalid'),
(6, 'maestro3@example.invalid'),
(7, 'alumno2@example.invalid'),
(8, 'alumno3@example.invalid'),
(9, 'direccion@example.invalid'),
(10, 'control2@example.invalid'),
(11, 'control3@example.invalid'),
(12, 'soporte2@example.invalid'),
(13, 'soporte3@example.invalid');

-- 4. Perfiles de personal: docentes y personal administrativo/técnico.
INSERT INTO employee_profiles
    (user_id, employee_code, department, job_title, employment_status)
VALUES
(2, 'EMP-DOC-0001', 'Académica', 'Docente', 'active'),
(3, 'EMP-ADM-0001', 'Control Escolar', 'Responsable de Control Escolar', 'active'),
(4, 'EMP-SOP-0001', 'Tecnologías de Información', 'Soporte Técnico', 'active'),
(5, 'EMP-DOC-0002', 'Ciencias Experimentales', 'Docente', 'active'),
(6, 'EMP-DOC-0003', 'Matemáticas', 'Docente', 'active'),
(9, 'EMP-DIR-0001', 'Dirección', 'Responsable de Dirección', 'active'),
(10, 'EMP-ADM-0002', 'Control Escolar', 'Asistente de Control Escolar', 'active'),
(11, 'EMP-ADM-0003', 'Control Escolar', 'Analista de Control Escolar', 'active'),
(12, 'EMP-SOP-0002', 'Tecnologías de Información', 'Soporte Técnico', 'active'),
(13, 'EMP-SOP-0003', 'Tecnologías de Información', 'Administrador de Sistemas', 'active');

INSERT INTO teacher_profiles (user_id, specialty, academic_degree) VALUES
(2, 'Electrónica y sistemas', 'Licenciatura'),
(5, 'Ciencias experimentales', 'Licenciatura'),
(6, 'Matemáticas', 'Licenciatura');

-- 5. Perfiles extendidos de alumnos; datos de identidad no incluidos en las cuentas de prueba.
INSERT INTO student_profiles
    (user_id, student_code, program, current_semester, cumulative_gpa, tutor_name,
     phone, emergency_contact, group_name, admission_date, enrollment_status, previous_school, shift)
VALUES
(1, 'ALU-2026-8492', 'Ingeniería en Electrónica y Telecomunicaciones', 6, 91.40,
 'Dr. Alberto Ríos', '+52 (951) 555-0142', 'María Pérez (Madre)', NULL, NULL, 'active', NULL, NULL),
(7, 'ALU-2026-0002', 'Bachillerato General', 2, 0.00, 'Tutor de prueba dos',
 NULL, NULL, '2A', '2026-08-03', 'active', NULL, 'morning'),
(8, 'ALU-2026-0003', 'Bachillerato General', 4, 0.00, 'Tutor de prueba tres',
 NULL, NULL, '4B', '2025-08-04', 'active', NULL, 'afternoon');

-- 6. Insertar Catálogo de Materias
INSERT INTO subjects (id, code, name, credits, semester_level) VALUES
(1, 'ACF0901', 'Calculo Diferencial', 5, 1),
(2, 'ACD0908', 'Desarrollo Sustentable', 5, 1),
(3, 'AEE1051', 'Probabilidad Y Estadistica', 5, 1),
(4, 'ETQ1006', 'Comunicacion Humana', 4, 1),
(5, 'ETQ1009', 'Desarrollo Humano', 4, 1),
(6, 'ACC0906', 'Fundamentos De Investigacion', 4, 1),
(7, 'AEC1058', 'Quimica', 4, 1),
(8, 'ACF0902', 'Calculo Integral', 5, 2),
(9, 'AEF1042', 'Mecanica Clasica', 5, 2),
(10, 'ETF1003', 'Analisis Numerico', 4, 2),
(11, 'ETD1021', 'Mediciones Electricas', 4, 2),
(12, 'ACA0907', 'Taller De Etica', 4, 2),
(13, 'ETD1024', 'Programacion Estructurada', 5, 2),
(14, 'ACF0904', 'Calculo Vectorial', 5, 3),
(15, 'ETF1027', 'Topicos Selectos De Fisica', 4, 3),
(16, 'ETF1014', 'Diseño Digital', 5, 3),
(17, 'ETF1017', 'Fisica De Semiconductores', 4, 3),
(18, 'ETF1004', 'Circuitos Electricos I', 5, 3),
(19, 'ETD1025', 'Programacion Visual', 5, 3),
(20, 'ETP1020', 'Marco Legal De La Empresa', 4, 3),
(21, 'ACF0905', 'Ecuaciones Diferenciales', 5, 4),
(22, 'AEF1020', 'Electromagnetismo', 5, 4),
(23, 'ETF1015', 'Diseño Digital Con Vhdl', 4, 4),
(24, 'ETF1012', 'Diodos Y Transistores', 5, 4),
(25, 'ETF1005', 'Circuitos Electricos II', 5, 4),
(26, 'ACF0903', 'Algebra Lineal', 5, 4),
(27, 'ETR1001', 'Administracion Gerencial', 4, 4),
(28, 'ETF1026', 'Teoria Electromagnetica', 4, 5),
(29, 'AEF1040', 'Maquinas Electricas', 5, 5),
(30, 'ETD1022', 'Microcontroladores', 5, 5),
(31, 'ETF1013', 'Diseño Con Transistores', 5, 5),
(32, 'AEF1009', 'Control I', 5, 5),
(33, 'ETF1023', 'Optoelectronica', 4, 5),
(34, 'ETP1018', 'Fundamentos Financieros', 4, 5),
(35, 'ACS1001', 'Actividades Complementarias', 2, 5),
(36, 'ETF1019', 'Introduccion A Las Telecomunicaciones', 4, 6),
(37, 'ETF1016', 'Electronica De Potencia', 5, 6),
(38, 'AEF1038', 'Instrumentacion', 5, 6),
(39, 'ETF1002', 'Amplificadores Operacionales', 5, 6),
(40, 'AEF1010', 'Control II', 5, 6),
(41, 'ETF1008', 'Controladores Logicos Programables', 5, 6),
(42, 'ACA0909', 'Taller De Investigacion I', 4, 6),
(43, 'TEF1302', 'Redes De Transmision De Datos', 5, 7),
(44, 'ETO1010', 'Desarrollo Profesional', 4, 7),
(45, 'ETF1007', 'Control Digital', 5, 7),
(46, 'ACA0910', 'Taller De Investigacion II', 4, 7),
(47, 'TEF1901', 'Procesamiento Digital De Señales', 5, 7),
(48, 'TEF1902', 'Redes De Transmision De Datos', 5, 7),
(49, 'SESIE10', 'Servicio Social', 10, 7),
(50, 'TEF1903', 'Microondas Terrestres Y Satelitales', 5, 8),
(51, 'TEF1904', 'Redes Convergentes', 5, 8),
(52, 'TEF1905', 'Comunicaciones Inalambricas', 5, 8),
(53, 'TEF1906', 'Comunicaciones Por Fibra Optica', 5, 8),
(54, 'ETO1011', 'Desarrollo Y Evaluación De Proyectos', 4, 8),
(55, 'REIO10', 'Residencia Profesional', 10, 9);

-- 7. Insertar Calificaciones Iniciales (Kardex del Alumno 1 en el periodo 2026-A)
INSERT INTO student_grades (user_id, subject_id, semester_period, unit_1, unit_2, unit_3, unit_4, status) VALUES
(1, 1, '2026-A', 90.00, 85.00, 92.00, NULL, 'Cursando'),
(1, 2, '2026-A', 88.00, 90.00, 85.00, NULL, 'Cursando'),
(1, 3, '2026-A', 95.00, 92.00, 90.00, NULL, 'Cursando'),
(1, 4, '2026-A', 82.00, 88.00, 86.00, NULL, 'Cursando');

-- 8. Asignar las materias del periodo al docente Maestro1 (Ana Torres)
INSERT INTO schedules (user_id, subject_id, semester_period, day_of_week, start_time, end_time, room) VALUES
(2, 1, '2026-A', 'Lunes', '07:00:00', '09:00:00', 'Lab. Electrónica 3'),
(2, 2, '2026-A', 'Martes', '09:00:00', '11:00:00', 'Aula 204'),
(2, 3, '2026-A', 'Miércoles', '11:00:00', '13:00:00', 'Lab. Redes 1'),
(2, 4, '2026-A', 'Jueves', '07:00:00', '09:00:00', 'Lab. Sistemas 2');
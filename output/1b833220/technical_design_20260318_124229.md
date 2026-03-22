# EduLive 平台采用微服务架构，将核心功能模块解耦为独立服务，通过 API 网关统一接入。前端使用响应式 Web 应用（React + TypeScript），后端服务基于 Node.js/Python 构建，视频处理与直播依赖云厂商（如阿里云、AWS 或自建）的媒体服务。数据库采用主从 PostgreSQL 存储结构化数据，Redis 用于会话与缓存，对象存储（如 S3/OSS）用于视频与作业文件。 - 技术设计方案

## 1. 架构风格
微服务架构（Microservices）

## 2. 服务组件

### Auth Service
- 职责：用户认证、角色权限校验、JWT Token 管理
- 技术栈：Node.js, Passport.js, bcrypt, Redis

### Course & Enrollment Service
- 职责：管理课程元数据、章节结构、学生选课关系
- 技术栈：Python (FastAPI), PostgreSQL

### Video On-Demand (VOD) Service
- 职责：处理视频上传、转码（HLS/DASH）、播放授权、进度记录
- 技术栈：FFmpeg, AWS MediaConvert / Aliyun MPS, S3/OSS, Node.js

### Live Streaming Service
- 职责：管理直播房间、WebRTC/RTMP 推拉流、互动状态同步（聊天、举手）
- 技术栈：WebRTC SFU (如 Mediasoup), Socket.IO, Redis Pub/Sub, Go (可选)

### Assignment & Grading Service
- 职责：作业提交、文件校验、成绩录入、评语管理
- 技术栈：Python (Django REST), PostgreSQL, S3/OSS

### Analytics & Reporting Service
- 职责：生成成绩统计报表（平均分、及格率）、支持 CSV 导出
- 技术栈：Python (Pandas), PostgreSQL, Celery

### API Gateway
- 职责：统一入口、路由、限流、认证透传
- 技术栈：Kong / Express Gateway

### Frontend Web App
- 职责：提供响应式 UI，集成播放器、直播组件、作业表单等
- 技术栈：React 18, TypeScript, Redux Toolkit, video.js, Mediasoup Client


## 3. 数据库设计（PostgreSQL (主从复制)）

### users
用户基本信息

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| id | UUID | False | 主键 |

| email | VARCHAR(255) | False | 唯一登录邮箱 |

| password_hash | TEXT | False | bcrypt 加密密码 |

| role | ENUM('student','teacher','admin') | False | 用户角色 |

| created_at | TIMESTAMP | False | 注册时间 |


### courses
课程信息

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| id | UUID | False | 主键 |

| title | VARCHAR(255) | False | 课程标题 |

| teacher_id | UUID | False | 教师外键 |

| is_live_enabled | BOOLEAN | False | 是否启用直播 |

| created_at | TIMESTAMP | False | 创建时间 |


### enrollments
学生选课关系

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| student_id | UUID | False | 学生外键 |

| course_id | UUID | False | 课程外键 |

| enrolled_at | TIMESTAMP | False | 选课时间 |


### chapters
课程章节

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| id | UUID | False | 主键 |

| course_id | UUID | False | 所属课程 |

| title | VARCHAR(255) | False | 章节标题 |

| video_url | TEXT | True | 点播视频 HLS URL |

| order_index | INTEGER | False | 排序序号 |


### watch_progress
学生观看进度

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| student_id | UUID | False | 学生ID |

| chapter_id | UUID | False | 章节ID |

| progress_seconds | INTEGER | False | 已观看秒数 |

| updated_at | TIMESTAMP | False | 最后更新时间 |


### assignments
作业任务

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| id | UUID | False | 主键 |

| course_id | UUID | False | 所属课程 |

| title | VARCHAR(255) | False | 作业标题 |

| description | TEXT | True | 作业描述 |

| due_at | TIMESTAMP | False | 截止时间 |

| created_at | TIMESTAMP | False | 创建时间 |


### submissions
学生作业提交

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| id | UUID | False | 主键 |

| assignment_id | UUID | False | 作业ID |

| student_id | UUID | False | 学生ID |

| file_url | TEXT | False | OSS/S3 文件路径 |

| file_type | VARCHAR(20) | False | 文件扩展名（白名单校验） |

| submitted_at | TIMESTAMP | False | 提交时间 |


### grades
成绩记录

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| submission_id | UUID | False | 提交ID（一对一） |

| score | NUMERIC(5,2) | True | 分数（0-100） |

| comment | TEXT | True | 教师评语 |

| graded_at | TIMESTAMP | True | 评分时间 |


### live_sessions
直播会话记录

| 字段 | 类型 | 可空 | 描述 |
|------|------|------|------|

| id | UUID | False | 主键 |

| course_id | UUID | False | 课程ID |

| start_time | TIMESTAMP | False | 开始时间 |

| end_time | TIMESTAMP | True | 结束时间 |

| recording_url | TEXT | True | 录制回放URL |

| is_recorded | BOOLEAN | False | 是否开启录制 |



## 4. API 端点

### POST /auth/login
用户登录，返回 JWT Token
- 认证：否

### GET /courses/enrolled
学生获取已选课程列表
- 认证：是

### GET /courses/{courseId}/chapters
获取课程章节列表（含视频URL）
- 认证：是

### PUT /watch-progress
更新观看进度
- 认证：是

### POST /live/start
教师发起直播（返回推流地址和房间ID）
- 认证：是

### GET /live/join/{roomId}
学生加入直播间（返回拉流地址和互动Token）
- 认证：是

### POST /assignments/{assignmentId}/submit
学生提交作业（预签名上传后回调）
- 认证：是

### GET /assignments/{assignmentId}/submissions
教师获取作业提交列表
- 认证：是

### PUT /grades/{submissionId}
教师录入成绩与评语
- 认证：是

### GET /grades/course/{courseId}/report
管理员获取课程成绩统计
- 认证：是

### GET /grades/course/{courseId}/export
导出成绩 CSV（触发后台任务）
- 认证：是


## 5. 技术风险

- **直播体验下降，学生无法参与互动** - WebRTC 在复杂网络环境下连接失败或延迟高
  - 缓解：采用 SFU 架构（如 Mediasoup）+ TURN 服务器；提供 RTMP 降级方案；前端实现自动重连与网络质量提示

- **教师需等待较长时间才能发布课程** - 视频转码耗时长，影响课程发布效率
  - 缓解：使用云厂商异步转码服务（如 AWS MediaConvert）；前端显示转码进度；支持低分辨率快速预览

- **平台安全风险** - 作业文件上传被恶意利用（如上传脚本）
  - 缓解：严格文件类型白名单（.pdf, .docx, .jpg, .png, .zip, .rar）；OSS 设置 Content-Type 强制覆盖；后端二次校验 Magic Number

- **直播卡顿或中断** - 高并发直播导致媒体服务器资源耗尽
  - 缓解：媒体服务水平扩展；使用 Kubernetes 自动扩缩容；设置单房间人数上限（如500人）；监控 CPU/带宽指标

- **学生成绩错误** - 成绩数据一致性问题（如重复录入）
  - 缓解：数据库唯一约束（submission_id）；前端防重复提交；操作日志审计


## 6. 代码骨架
```

backend/

  ├── auth-service/

  ├── course-service/

  ├── vod-service/

  ├── live-service/

  ├── assignment-service/

  ├── reporting-service/

  └── gateway/

frontend/

  ├── public/

  ├── src/

  │   ├── components/

  │   ├── pages/

  │   ├── services/

// API 调用封装

  │   ├── utils/

// 播放器、直播 SDK 封装

  │   └── App.tsx

  └── package.json

infra/

  ├── docker-compose.yml

  ├── k8s/

  └── terraform/

```
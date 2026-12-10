import {
  Body,
  Controller,
  Delete,
  ForbiddenException,
  Get,
  HttpCode,
  HttpStatus,
  Param,
  ParseUUIDPipe,
  Post,
} from '@nestjs/common';

import { Throttle } from '@nestjs/throttler';
import { ApiBearerAuth } from '@nestjs/swagger';
import { CreateUserRoleDto } from './dto/create-user-role.dto.js';
import { UserRolesService } from './user-roles.service.js';
import { Roles } from '../auth/decorators/roles/roles.decorator.js';
import { CurrentUser } from '../auth/decorators/current-user/current-user.decorator.js';
import type { AuthenticatedUser } from '../auth/interfaces/authenticated-user/authenticated-user.interface.js';

@Controller('user-roles')
@ApiBearerAuth()
export class UserRolesController {
  constructor(private readonly userRolesService: UserRolesService) {}

  @Post()
  @Roles('ADMIN')
  @Throttle({
    default: {
      limit: 20,
      ttl: 60_000,
    },
  })
  create(
    @Body()
    dto: CreateUserRoleDto,
    @CurrentUser() actor: AuthenticatedUser,
  ) {
    if (dto.userId === actor.userId) {
      throw new ForbiddenException('No puedes cambiar tus propios roles');
    }
    return this.userRolesService.create(dto);
  }

  @Get('user/:userId')
  @Roles('ADMIN', 'OPERADOR')
  findByUser(
    @Param(
      'userId',
      new ParseUUIDPipe({
        version: '4',
      }),
    )
    userId: string,
  ) {
    return this.userRolesService.findByUser(userId);
  }

  @Delete(':userId/:roleId')
  @Roles('ADMIN')
  @HttpCode(HttpStatus.NO_CONTENT)
  async remove(
    @Param(
      'userId',
      new ParseUUIDPipe({
        version: '4',
      }),
    )
    userId: string,

    @Param(
      'roleId',
      new ParseUUIDPipe({
        version: '4',
      }),
    )
    roleId: string,
    @CurrentUser() actor: AuthenticatedUser,
  ): Promise<void> {
    if (userId === actor.userId) {
      throw new ForbiddenException('No puedes cambiar tus propios roles');
    }
    await this.userRolesService.remove(userId, roleId);
  }
}

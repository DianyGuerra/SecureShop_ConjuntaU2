import {
  Transform,
} from 'class-transformer';
import { ApiProperty } from '@nestjs/swagger';

import {
  IsString,
  MaxLength,
  MinLength,
} from 'class-validator';

export class LoginDto {

  @Transform(
    ({ value }) =>
      typeof value === 'string'
        ? value.trim().toLowerCase()
        : value,
  )
  @IsString()
  @ApiProperty({ example: 'jperez' })
  @MinLength(4)
  @MaxLength(150)
  identifier!: string;

  @IsString()
  @ApiProperty({ type: String, format: 'password', writeOnly: true })
  @MinLength(1)
  @MaxLength(128)
  password!: string;
}
